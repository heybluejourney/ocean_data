# =============================================================================
# services/recommend.py : 주방장(service) - "제주 동·서·남·북 중 어디가 좋은가" 를 계산하는 곳
# -----------------------------------------------------------------------------
# - 카운터(routers/recommend.py)가 부르는 함수
#     get_recommendation(db, activity, exclude_spots) → POST /api/regions/recommend
# - 순서
#     1) 24곳의 지금 상태를 가져옴  : services/status.py 의 get_all_spots() 를 그대로 다시 씀
#                                     (등급 규칙 calc_level 도 그 안에서 같이 적용됨)
#        → 항·포구·부두·추자도는 자동으로 뺌 : is_auto_excluded() (24곳 중 11곳, 남는 곳 13곳)
#     2) 방향 나누기               : direction_of() - 한라산에서 본 각도로 동·서·남·북
#     3) 지점 점수                 : score_spot()   - 등급 60% + 활동 적합도 40%
#     4) 방향별 집계 → 1등 방향    : recommend()
# - AI 를 부르지 않습니다. 등급처럼 "같은 값이면 언제나 같은 추천"이 나와야 하기 때문입니다.
# - 2)~4) 는 DB 없이 목록(list[dict])만 받는 순수 함수라서, 테스트에서 가짜 지점 목록으로 바로 시험합니다.
#
# 안전 규칙 (가장 중요)
#   "금지"(풍랑·태풍 특보) 지점은 어떤 활동이든 0점이고 추천 대상(eligible)에서 뺍니다.
#   서핑처럼 파도를 좋아하는 활동이라도 특보가 있으면 추천하지 않습니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 자료형 표시(Session)에만 사용. 실제 조회는 repositories 가 함
# =============================================================================

# --- 기본 내장 모듈 ---
import math  # atan2(각도 계산), cos, radians(도 → 라디안), degrees(라디안 → 도)
from datetime import datetime

# --- 외부 라이브러리 ---
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.services import status as status_service  # 24곳의 지금 상태 (등급 포함)

# --- 방향 나누기 기준 ---
# 제주도 한가운데인 한라산 정상 좌표. 지점이 여기서 어느 쪽에 있는지로 방향을 정합니다.
HALLASAN_LAT = 33.3617
HALLASAN_LON = 126.5292
DIRECTIONS = ("동", "서", "남", "북")  # 결과를 늘 이 순서로 만들기 위한 기준 (점수가 같을 때도 이 순서)

# --- 점수 기준 ---
# 등급 점수. "금지"는 여기 없음 → 따로 0점 처리하고 추천 대상에서 뺌
LEVEL_SCORES = {"좋음": 100, "현장확인필요": 50, "위험": 0}
LEVEL_WEIGHT = 0.6  # 지점 점수 = 등급 점수 × 0.6 + 활동 적합도 × 0.4
FIT_WEIGHT = 0.4
UNKNOWN_FIT = 50    # 파고·풍속 값이 비어 있으면 "좋은지 나쁜지 모름" → 중간 점수

# 활동별로 알맞은 파고 범위(m)와 최대 풍속(m/s)
#   서핑은 파도가 있어야 좋지만, 1.5m 이상은 등급이 "위험"이라 범위를 1.4m 까지로 둡니다.
ACTIVITY_RULES = {
    "해수욕": {"wave": (0.0, 0.5), "max_wind": 5.0},
    "서핑":   {"wave": (0.8, 1.4), "max_wind": 8.0},
    "낚시":   {"wave": (0.0, 1.0), "max_wind": 7.0},
    "산책":   {"wave": (0.0, 1.4), "max_wind": 6.0},
}
WAVE_PENALTY_PER_M = 100   # 알맞은 범위에서 1m 벗어날 때마다 깎는 점수 (0.1m 벗어나면 -10)
WIND_PENALTY_PER_MS = 20   # 최대 풍속을 1m/s 넘을 때마다 깎는 점수

# --- 자동 제외 규칙 (12-17 결정) ---
# 손님이 exclude_spots 에 적지 않아도 서버가 항상 빼는 지점입니다.
#   - 항·포구·부두 : 배가 드나드는 곳이라 해수욕·서핑 같은 활동 장소로 추천하지 않음
#   - 추자도  : 일단 모두 제외 (본섬에서 멀리 떨어진 섬)
# 이름으로 판단하므로, 지점 이름 규칙이 바뀌면 여기와 테스트(test_auto_excluded_real_spots)를 같이 고칩니다.
PORT_SUFFIX = "항"          # 이름의 낱말 하나가 "항"으로 끝나면 (예: "우도면 천진항")
PORT_WORD = "포구"          # 이름에 "포구"가 들어 있으면 (예: "판포리 포구")
PIER_WORD = "부두"          # 이름에 "부두"가 들어 있으면 (예: "탑동서부두")
CHUJA_PREFIX = "추자"       # 이름이 "추자"로 시작하면 (예: "추자면사무소 옥상")


class UnknownSpotError(ValueError):
    """exclude_spots 에 없는 지점 이름이 들어 있을 때. 카운터가 422 번호표로 바꿔 돌려줍니다.

    - class 이름(부모) : 부모 클래스를 물려받아 새 오류 종류를 만드는 문법
    - ValueError : "값이 잘못됐다"는 뜻의 파이썬 기본 오류
    """

    def __init__(self, names: list[str]):
        self.names = names
        super().__init__(f"없는 지점입니다: {', '.join(names)}")  # super() : 부모 클래스의 __init__ 실행


# =============================================================================
# 1-1) 자동 제외
# =============================================================================
def is_auto_excluded(name: str) -> bool:
    """항·포구·부두·추자도 지점이면 True.

    - "상황실"의 "황"처럼 글자 중간에 비슷한 글자가 있어도 걸리지 않도록,
      "항"은 이름 전체가 아니라 띄어쓰기로 나눈 낱말의 "끝 글자"만 봅니다.
    - name.split() : 띄어쓰기 기준으로 나눈 낱말 목록. "우도면 천진항" → ["우도면", "천진항"]
    - str.endswith(x) / str.startswith(x) : 글자가 x 로 끝나는지 / 시작하는지
    """
    if name.startswith(CHUJA_PREFIX):
        return True
    # any(...) : 둘 중 하나라도 이름에 들어 있으면 True
    if any(word in name for word in (PORT_WORD, PIER_WORD)):
        return True
    return any(word.endswith(PORT_SUFFIX) for word in name.split())


# =============================================================================
# 2) 방향 나누기
# =============================================================================
def direction_of(latitude: float, longitude: float) -> str:
    """한라산에서 본 지점의 방향(동·서·남·북)을 돌려줍니다.

    - 동쪽을 0도로 두고 반시계 방향으로 각도를 잽니다. (수학 시간의 좌표평면과 같음)
          북: 45~135도 / 서: 135~225도 / 남: 225~315도 / 동: 그 밖
    - 경도 1도의 실제 거리는 위도 1도보다 짧습니다(제주 위도에서 약 0.83배).
      그래서 경도 차이에 cos(위도)를 곱해 실제 거리 비율로 맞춘 뒤 각도를 잽니다.
    """
    dx = (longitude - HALLASAN_LON) * math.cos(math.radians(HALLASAN_LAT))  # 동(+)·서(-) 거리
    dy = latitude - HALLASAN_LAT                                              # 북(+)·남(-) 거리
    # math.atan2(dy, dx) : 점 (dx, dy) 가 x축(동쪽)과 이루는 각도(라디안, -π~π)
    # % 360 : 음수 각도(예: -90)를 0~360 사이(270)로 바꿈
    angle = math.degrees(math.atan2(dy, dx)) % 360
    if 45 <= angle < 135:
        return "북"
    if 135 <= angle < 225:
        return "서"
    if 225 <= angle < 315:
        return "남"
    return "동"


# =============================================================================
# 3) 지점 점수
# =============================================================================
def wave_fit(wave_height: float | None, low: float, high: float) -> float:
    """파고가 활동에 얼마나 알맞은지 0~100. 범위 안이면 100, 벗어난 만큼 깎습니다."""
    if wave_height is None:
        return UNKNOWN_FIT
    if low <= wave_height <= high:  # 파이썬은 a <= x <= b 처럼 비교를 이어 쓸 수 있음
        return 100
    distance = low - wave_height if wave_height < low else wave_height - high  # 범위에서 벗어난 거리(m)
    return max(0, 100 - distance * WAVE_PENALTY_PER_M)  # max(0, …) : 0 아래로는 안 내려가게


def wind_fit(wind_speed: float | None, max_wind: float) -> float:
    """풍속이 활동에 얼마나 알맞은지 0~100. 최대 풍속 이하면 100, 넘은 만큼 깎습니다."""
    if wind_speed is None:
        return UNKNOWN_FIT
    if wind_speed <= max_wind:
        return 100
    return max(0, 100 - (wind_speed - max_wind) * WIND_PENALTY_PER_MS)


def score_spot(spot: dict, activity: str) -> dict:
    """지점 하나(get_all_spots 의 한 줄)에 방향과 점수를 붙여 돌려줍니다.

    - 금지 지점 : 0점, eligible=False (추천 대상 아님)
    - 그 밖     : 등급 점수 × 0.6 + 활동 적합도 × 0.4  (활동 적합도 = 파고·풍속 적합도의 평균)
    """
    rule = ACTIVITY_RULES[activity]
    level = spot["level"]
    if level == "금지":
        score, eligible = 0.0, False
    else:
        fit = (wave_fit(spot["wave_height"], *rule["wave"]) + wind_fit(spot["wind_speed"], rule["max_wind"])) / 2
        # *rule["wave"] : 튜플 (0.0, 0.5) 를 풀어서 low=0.0, high=0.5 두 인자로 넘김
        score = round(LEVEL_SCORES[level] * LEVEL_WEIGHT + fit * FIT_WEIGHT, 1)  # round(값, 1) : 소수 첫째 자리까지
        eligible = True
    return {
        "spot": spot["spot"],
        "direction": direction_of(spot["latitude"], spot["longitude"]),
        "level": level,
        "wave_height": spot["wave_height"],
        "wind_speed": spot["wind_speed"],
        "score": score,
        "eligible": eligible,
    }


# =============================================================================
# 4) 방향별 집계 → 1등 방향
# =============================================================================
def summarize_region(direction: str, scored: list[dict]) -> dict:
    """한 방향에 속한 지점들(scored)을 모아 평균 점수·등급별 개수·최고 지점을 냅니다."""
    # sorted(..., key=lambda s: (-s["score"], s["spot"])) : 점수 높은 순, 같으면 이름 순
    #   lambda s: ... : 이름 없는 한 줄짜리 함수. 정렬 기준을 정할 때 자주 씀
    spots = sorted(scored, key=lambda s: (-s["score"], s["spot"]))
    eligible = [s for s in spots if s["eligible"]]  # 리스트 컴프리헨션 : 조건에 맞는 것만 골라 새 목록

    level_counts: dict[str, int] = {}
    for s in spots:
        # dict.get(키, 기본값) : 키가 없으면 기본값(0)을 돌려줌 → 처음 나온 등급도 바로 +1
        level_counts[s["level"]] = level_counts.get(s["level"], 0) + 1

    return {
        "direction": direction,
        # 추천 대상이 하나도 없으면(모두 금지이거나 지점이 없으면) 점수를 매기지 않음 → None
        "score": round(sum(s["score"] for s in eligible) / len(eligible), 1) if eligible else None,
        "spot_count": len(spots),
        "eligible_count": len(eligible),
        "level_counts": level_counts,
        "best_spot": eligible[0]["spot"] if eligible else None,
        "spots": spots,
    }


def make_reason(best: dict | None, used_count: int) -> str:
    """추천 이유 한 줄."""
    if used_count == 0:
        return "계산할 지점이 없습니다. (모든 지점을 제외했어요)"
    if best is None:
        return "추천할 방향이 없습니다. 모든 지점이 금지(풍랑·태풍 특보) 상태예요."
    good = best["level_counts"].get("좋음", 0)
    return f"{best['direction']}쪽: 평균 {best['score']}점, 좋음 {good}곳 (추천 지점: {best['best_spot']})"


def recommend(spots: list[dict], activity: str, exclude_spots: list[str] | None = None) -> dict:
    """지점 목록(get_all_spots 결과)으로 방향 추천 결과를 만듭니다. DB 를 쓰지 않는 순수 함수.

    매개변수
        spots         : [{"spot", "latitude", "longitude", "level", "wave_height", "wind_speed", "stale"}, ...]
        activity      : "해수욕" · "서핑" · "낚시" · "산책"
        exclude_spots : 손님이 뺄 지점 이름 목록. 없는 이름이 있으면 UnknownSpotError
                        (항·포구·부두·추자도 이름을 적어도 오류는 아님. 어차피 자동으로 빠짐)
    """
    exclude = set(exclude_spots or [])  # set : 중복 없는 모음. "in" 검사가 빠름
    unknown = sorted(exclude - {s["spot"] for s in spots})  # 집합 빼기 : 목록에 없는 이름만 남음
    if unknown:
        raise UnknownSpotError(unknown)

    # 서버 규칙으로 항상 빼는 지점 (항·포구·부두·추자도)
    auto_excluded = sorted(s["spot"] for s in spots if is_auto_excluded(s["spot"]))
    exclude |= set(auto_excluded)  # |= : 집합 합치기. 손님이 뺀 것 + 자동으로 뺀 것

    used = [s for s in spots if s["spot"] not in exclude]
    scored = [score_spot(s, activity) for s in used]

    # 방향 4개를 모두 만듭니다. 지점이 하나도 없는 방향도 "score=None" 으로 결과에 남김
    regions = [summarize_region(d, [s for s in scored if s["direction"] == d]) for d in DIRECTIONS]
    # 정렬 기준 (앞에서부터 비교)
    #   1) 점수가 있는 방향 먼저 (r["score"] is None → False(0)가 True(1)보다 앞)
    #   2) 점수 높은 순   3) 추천 대상 지점이 많은 순   4) 동·서·남·북 순서
    regions.sort(key=lambda r: (
        r["score"] is None,
        -(r["score"] or 0),
        -r["eligible_count"],
        DIRECTIONS.index(r["direction"]),
    ))
    best = regions[0] if regions[0]["score"] is not None else None

    return {
        "activity": activity,
        "best": best["direction"] if best else None,
        "reason": make_reason(best, len(used)),
        "stale": any(s["stale"] for s in used),  # 계산에 쓴 지점 중 하나라도 오래됐으면 True
        "auto_excluded": auto_excluded,
        "regions": regions,
    }


# =============================================================================
# 카운터가 부르는 함수
# =============================================================================
def get_recommendation(db: Session, activity: str, exclude_spots: list[str],
                       now: datetime | None = None) -> dict:
    """DB 에서 24곳의 지금 상태를 읽고, 조건(활동·제외 지점)에 맞춰 방향을 추천합니다."""
    spots = status_service.get_all_spots(db, now)  # 등급까지 계산된 24곳 요약 (AI 는 부르지 않음)
    return recommend(spots, activity, exclude_spots)
