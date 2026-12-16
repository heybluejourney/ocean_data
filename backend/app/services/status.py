# =============================================================================
# services/status.py : 주방장(service) - 지점의 "지금 상태"를 만드는 곳
# -----------------------------------------------------------------------------
# - 주방장이 하는 일 (note/3.service.md)
#     1) 지금 값 골라 담기   : 창고 직원(repositories)에게 지점의 "지금 한 줄"씩 부탁
#     2) 신선도 확인        : 입고 장부(collect_log)를 보고 오래된 재료에 "최신 아님"(stale) 딱지
#     3) 등급 정하기        : calc_level() - AI가 아니라 "코드(규칙)"가 정합니다.
#                            같은 숫자를 넣으면 언제나 같은 등급이 나와야 하기 때문입니다.
#     4) 브리핑 문장        : 지점 하나를 볼 때 AI(Gemini) 문장 → services/briefing.py
#                            AI 가 실패하면 정해 둔 기본 문장(default_briefing)
# - 카운터(routers/status.py)가 부르는 함수
#     get_spot_status(db, spot)  : 지점 하나의 지금 상태   → GET /api/status?spot=애월
#     get_all_spots(db)          : 지점 24곳의 요약 목록   → GET /api/spots
#     get_warning_status(db)     : 지금 살아 있는 특보·태풍 → GET /api/warnings
# - 주방장은 창고에 직접 가지 않습니다. select() 같은 DB 코드는 이 파일에 없습니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 자료형 표시(Session)에만 사용. 실제 조회는 repositories 가 함
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta  # 지금 시각, 시간 간격(몇 시간 지났나 비교)
from zoneinfo import ZoneInfo  # 시간대. "Asia/Seoul" = 한국 시간(+09:00)

# --- 외부 라이브러리 ---
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.repositories import forecast_repo, log_repo, point_repo, roms_repo, tide_repo, warning_repo
from app.services import briefing  # AI 브리핑 (실패하면 기본 문장)
from app.services.warning import active_warnings

KST = ZoneInfo("Asia/Seoul")

# --- 등급 기준값 (12-16 팀 결정) ---
# 숫자를 코드 곳곳에 직접 쓰지 않고 이름을 붙여 위에 모아 둡니다.
# 기준이 바뀌면 이 네 줄만 고치면 됩니다.
DANGER_WAVE_HEIGHT = 1.5   # 위험: 파고(m)가 이 값 "이상"이면
DANGER_WIND_SPEED = 10.0   # 위험: 풍속(m/s)이 이 값 "이상"이면
GOOD_WAVE_HEIGHT = 0.5     # 좋음: 파고(m)가 이 값 "이하"이고
GOOD_WIND_SPEED = 5.0      # 좋음: 풍속(m/s)도 이 값 "이하"이면

# 특보 제목에 이 낱말이 들어 있으면 "금지"입니다. (예: "풍랑주의보", "태풍경보")
BAN_WARNING_WORDS = ("풍랑", "태풍")


def calc_level(wave_height, wind_speed, warnings):
    """바다상태 등급을 정합니다. 위에서부터 차례로 검사하고, 먼저 맞는 등급을 돌려줍니다.

    매개변수
        wave_height : 파고(m). 값이 없으면 None
        wind_speed  : 풍속(m/s). 값이 없으면 None
        warnings    : 지금 발효 중인 특보 제목 문자열 목록 (예: ["풍랑주의보"]). 없으면 []

    돌려주는 값 (4가지 중 하나)
        "금지"         : 풍랑·태풍 특보 발효 중
        "위험"         : 파고 1.5m 이상 또는 풍속 10m/s 이상
        "좋음"         : 파고 0.5m 이하 그리고 풍속 5m/s 이하
        "현장확인필요" : 위험과 좋음 사이 (값이 비어 있을 때도 여기)
    """
    # 1) 금지: 특보 제목 중 하나라도 "풍랑"이나 "태풍"이 들어 있으면
    #    any(...) : 안에 있는 것 중 하나라도 True 이면 True 를 돌려주는 내장 함수
    #    "풍랑" in title : 문자열 title 안에 "풍랑"이라는 글자가 들어 있는지 확인
    if any(word in title for title in warnings for word in BAN_WARNING_WORDS):
        return "금지"

    # 2) 위험: 파고 1.5m 이상 "또는(or)" 풍속 10m/s 이상
    #    None 과 숫자는 크기를 비교할 수 없어서(오류 발생), "is not None"으로 먼저 확인합니다.
    #    and 는 앞이 False 이면 뒤를 아예 보지 않으므로, None 일 때 비교 오류가 나지 않습니다.
    wave_danger = wave_height is not None and wave_height >= DANGER_WAVE_HEIGHT
    wind_danger = wind_speed is not None and wind_speed >= DANGER_WIND_SPEED
    if wave_danger or wind_danger:
        return "위험"

    # 3) 좋음: 파고 0.5m 이하 "그리고(and)" 풍속 5m/s 이하 → 둘 다 맞아야 합니다.
    #    둘 중 하나라도 None 이면 좋다고 단정할 수 없으니 좋음이 아닙니다.
    wave_good = wave_height is not None and wave_height <= GOOD_WAVE_HEIGHT
    wind_good = wind_speed is not None and wind_speed <= GOOD_WIND_SPEED
    if wave_good and wind_good:
        return "좋음"

    # 4) 현장확인필요: 위 세 가지에 모두 안 걸린 경우 (위험과 좋음 사이, 또는 값이 비어 있음)
    return "현장확인필요"


# =============================================================================
# 아래부터: 창고 직원에게 재료를 받아 "지금 상태" 한 접시를 차리는 부분
# =============================================================================

# --- 신선도 기준 (API별로 "마지막 성공 수집이 몇 시간보다 오래되면 최신 아님"인지) ---
#   수집 주기보다 넉넉하게 잡았습니다. 예) 단기예보는 3시간마다 발표 → 6시간 넘으면 최신 아님
#   ※ 아직 입고 시간표(스케줄러)가 없어서, 수집기를 손으로 돌리지 않으면 시간이 지나며 stale 이 됩니다.
STALE_HOURS = {
    "short_forecast": 6,       # 기상청 단기예보: 3시간마다 발표
    "weather_warning": 3,      # 기상특보: 언제든 바뀔 수 있어서 짧게
    "roms_forecast": 26,       # ROMS 예측: 하루 1번 발표 + 여유 2시간
    "tidebed_prediction": 26,  # TideBED 예측 조위: 오늘 하루치를 하루 1번
    "tide_forecast": 26,       # 조석예보 만조·간조: 오늘·내일치를 하루 1번
}

# 화면에 보여 줄 API 이름 (브리핑 문장에 씀)
SOURCE_LABELS = {
    "short_forecast": "단기예보",
    "weather_warning": "기상특보",
    "roms_forecast": "예측 수온",
    "tidebed_prediction": "예측 조위",
    "tide_forecast": "만조·간조",
}

# 기상청 단기예보 코드값 → 사람이 읽는 말
SKY_NAMES = {"1": "맑음", "3": "구름많음", "4": "흐림"}
PTY_NAMES = {"0": "없음", "1": "비", "2": "비/눈", "3": "눈", "4": "소나기"}

# 8방위. 북(0도)부터 시계 방향으로 45도씩
WIND_DIRECTIONS = ["북", "북동", "동", "남동", "남", "남서", "서", "북서"]


def now_kst() -> datetime:
    """지금 한국 시각 (시간대 포함). DB의 시각 열이 시간대를 가지므로 비교하려면 맞춰야 합니다."""
    return datetime.now(KST)


def wind_dir_name(degree: float | None) -> str | None:
    """풍향 각도(도)를 8방위 이름으로 바꿉니다. 예) 315 → "북서", 113 → "남동"

    - 한 방위가 45도를 차지하고, 북은 337.5~22.5도입니다.
      그래서 22.5도를 더한 뒤 45로 나눈 몫이 방위 번호가 됩니다.
    - // : 나눗셈의 몫(정수 부분)만 구하는 연산자,  % 8 : 8로 나눈 나머지 (360도 근처가 다시 0=북이 되게)
    """
    if degree is None:
        return None
    return WIND_DIRECTIONS[int((degree + 22.5) // 45) % 8]


def is_stale(last_success_at: datetime | None, now: datetime, hours: int) -> bool:
    """마지막 성공 수집이 hours 시간보다 오래됐으면 True. 한 번도 성공 못 했으면(None) 역시 True."""
    if last_success_at is None:
        return True
    return now - last_success_at > timedelta(hours=hours)
    # 시각 - 시각 = timedelta(시간 간격). 간격끼리는 크기 비교가 됩니다.


def build_freshness(db: Session, now: datetime) -> dict:
    """입고 장부를 읽어 API별 {마지막 성공 시각, 최신 아님 여부}를 만듭니다.

    돌려주는 값 예:
        {"short_forecast": {"last_success_at": 2026-12-15 12:37, "stale": True}, ...}
    """
    # {log.api_name: log for ...} : API 이름으로 바로 찾을 수 있게 딕셔너리로 바꿈
    logs = {log.api_name: log for log in log_repo.find_all(db)}
    freshness = {}
    for api_name, hours in STALE_HOURS.items():
        log = logs.get(api_name)  # .get : 키가 없으면 오류 대신 None
        last = log.last_success_at if log else None
        freshness[api_name] = {"last_success_at": last, "stale": is_stale(last, now, hours)}
    return freshness


def load_shared(db: Session, now: datetime) -> dict:
    """지점마다 똑같은 재료(특보, 입고 장부)는 한 번만 꺼내 둡니다.

    - 24곳 목록을 만들 때 특보를 24번 꺼내지 않으려고 따로 뺐습니다.
    - "forecast" 는 행정시별 단기예보를 담아 둘 빈 칸 (처음 쓸 때 채움 → build_status 참고)
    - 특보는 수집기가 받는 기간(최근 7일 = 168시간)을 모두 읽어야 "아직 해제 안 된 특보"를 놓치지 않습니다.
    """
    return {
        "warnings": active_warnings(warning_repo.find_recent(db, now, hours=168)),
        "freshness": build_freshness(db, now),
        "forecast": {},
    }


def _value(row):
    """창고 직원이 준 행에서 숫자 값만 꺼냅니다. 행이 없으면 None.
    (이름 앞의 _ : "이 파일 안에서만 쓰는 도우미 함수"라는 파이썬 관례)"""
    return row.value_num if row is not None else None


def _tide_time(row):
    """조석예보 행 → {"at": 시각, "level": 조위cm}. 행이 없으면 None."""
    if row is None:
        return None
    return {"at": row.predicted_at, "level": row.tide_level}


def build_status(db: Session, point, now: datetime, shared: dict) -> dict:
    """지점(point = CoastPoint 행) 하나의 "지금 상태" 딕셔너리를 차립니다."""
    # 1) 지금 값 골라 담기 ------------------------------------------------------
    # 지점 앞 바다의 예측 수온·유속 (가장 가까운 ROMS 격자)
    roms = roms_repo.find_now(db, point.latitude, point.longitude, now)

    # 행정시(제주시/서귀포시) 격자의 단기예보. 같은 행정시 지점끼리는 한 번 꺼낸 것을 같이 씀
    #   setdefault 대신 if 로 쓴 이유: 꺼내는 일(쿼리)을 정말 처음 한 번만 하려고
    if point.city not in shared["forecast"]:
        shared["forecast"][point.city] = forecast_repo.find_now_many(db, point.city, now)
    fcst = shared["forecast"][point.city]
    wave = fcst.get("WAV")  # 파고
    wind = fcst.get("WSD")  # 풍속

    # 지점의 지금 예측 조위 + 가장 가까운 관측소의 다음 만조·간조
    tide_now = tide_repo.find_point_now(db, point.point_id, now)
    station = tide_repo.find_nearest_station(db, point.latitude, point.longitude)
    next_high = next_low = None  # 두 변수를 한 줄에 같이 None 으로
    if station is not None:
        next_high = tide_repo.find_next(db, station.obs_code, now, is_high_tide=True)
        next_low = tide_repo.find_next(db, station.obs_code, now, is_high_tide=False)

    warnings = shared["warnings"]

    # 2) 신선도 확인 ------------------------------------------------------------
    freshness = shared["freshness"]
    # any(...) : 하나라도 stale 이면 True → 화면에 "최신 아님" 표시
    stale = any(info["stale"] for info in freshness.values())

    # 3) 등급 정하기 (규칙) -----------------------------------------------------
    level = calc_level(_value(wave), _value(wind), warnings)

    # 4) 접시에 담기 ------------------------------------------------------------
    #   datetime 은 그대로 둬도 FastAPI 가 "2026-12-16T17:00:00+09:00" 같은 글자로 바꿔 응답합니다.
    status = {
        "spot": point.name,
        "point_id": point.point_id,
        "city": point.city,
        "latitude": float(point.latitude),   # Decimal → float (JSON 숫자로 내보내려고)
        "longitude": float(point.longitude),
        "base_time": now,                    # 이 상태를 만든 기준 시각
        "level": level,
        # 바다 (ROMS 는 관측이 아니라 "예측"값이라 꼭 표시)
        "water_temp": roms.water_temp if roms else None,
        "water_temp_type": "예측",
        "current_speed": roms.current_speed if roms else None,
        # 날씨 (단기예보)
        "wave_height": _value(wave),
        "wind_speed": _value(wind),
        "wind_dir": _value(fcst.get("VEC")),
        "wind_dir_name": wind_dir_name(_value(fcst.get("VEC"))),
        "air_temp": _value(fcst.get("TMP")),
        "sky": SKY_NAMES.get(fcst["SKY"].fcst_value) if "SKY" in fcst else None,
        "rain_type": PTY_NAMES.get(fcst["PTY"].fcst_value) if "PTY" in fcst else None,
        "rain_prob": _value(fcst.get("POP")),
        "forecast_at": wave.forecast_at if wave else None,
        # 물때
        "tide_level": tide_now.tide_level if tide_now else None,
        "tide_station": station.obs_name if station else None,
        "next_high_tide": _tide_time(next_high),
        "next_low_tide": _tide_time(next_low),
        # 특보·신선도
        "warnings": warnings,
        "stale": stale,
        "freshness": freshness,
    }
    status["briefing"] = default_briefing(status)
    status["briefing_source"] = "기본 문장"  # get_spot_status 에서 AI 문장으로 바뀌면 "AI"
    return status


def default_briefing(status: dict) -> str:
    """AI 없이 숫자와 등급으로 만드는 기본 안내 문장.

    - AI 서버가 꺼져 있거나 느릴 때도 화면에 이 문장이 들어갑니다. (note/3.service.md 4번)
    - 값이 비어 있는 항목은 문장에서 뺍니다.
    """
    parts = []  # "파고 0.5m" 같은 조각을 모았다가 " · " 로 이어 붙임
    if status["wave_height"] is not None:
        parts.append(f"파고 {status['wave_height']:g}m")  # :g → 0.50 대신 0.5 처럼 짧게
    if status["wind_speed"] is not None:
        wind_dir = f"({status['wind_dir_name']}풍)" if status["wind_dir_name"] else ""
        parts.append(f"풍속 {status['wind_speed']:g}m/s{wind_dir}")
    if status["water_temp"] is not None:
        parts.append(f"수온 {status['water_temp']:.1f}℃(예측)")

    text = f"{status['spot']} 바다는 지금 '{status['level']}'이에요."
    if parts:
        text += " " + " · ".join(parts) + "."
    if status["warnings"]:
        text += f" 발효 중 특보: {', '.join(status['warnings'])}."
    stale_names = [SOURCE_LABELS[name] for name, info in status["freshness"].items() if info["stale"]]
    if stale_names:
        text += f" ({', '.join(stale_names)} 자료가 최신이 아니에요.)"
    return text


# =============================================================================
# 카운터(routers)가 부르는 함수 3개
# =============================================================================

def get_spot_status(db: Session, spot: str, now: datetime | None = None) -> dict | None:
    """지점 이름 하나의 지금 상태. 없는 지점이면 None (카운터가 404 로 바꿈).

    - now 를 주지 않으면 지금 시각. 시험할 때는 "12-11 12시라고 치고" 넣어 볼 수 있습니다.
    """
    now = now or now_kst()  # or : 앞이 None 이면 뒤의 값을 씀
    point = point_repo.find_by_name(db, spot)
    if point is None:
        return None
    status = build_status(db, point, now, load_shared(db, now))
    # AI 브리핑은 지점 하나를 볼 때만 부릅니다. (/api/spots 24곳 목록에서는 안 부름 → 호출 한도 절약)
    # 실패하면 build_status 가 넣어 둔 기본 문장이 그대로 남습니다.
    status["briefing"], status["briefing_source"] = briefing.get_briefing(status, now)
    #   a, b = (값1, 값2) : 튜플을 풀어서 두 변수에 한 번에 넣기
    return status


def get_all_spots(db: Session, now: datetime | None = None) -> list[dict]:
    """지점 24곳의 요약 목록 (대시보드 카드 배치용).

    - 카드에 필요한 값만 남겨서 가볍게 돌려줍니다. 자세한 값은 /api/status 에서.
    """
    now = now or now_kst()
    shared = load_shared(db, now)  # 특보·장부·단기예보는 24곳이 함께 씀
    keys = ("spot", "point_id", "city", "latitude", "longitude", "level",
            "water_temp", "wave_height", "wind_speed", "stale")
    result = []
    for point in point_repo.find_all(db):
        status = build_status(db, point, now, shared)
        result.append({key: status[key] for key in keys})
    return result


def get_warning_status(db: Session, now: datetime | None = None) -> dict:
    """지금 살아 있는 특보와 최근 태풍정보 (화면 위쪽 특보 띠용)."""
    now = now or now_kst()
    recent = warning_repo.find_recent(db, now, hours=168)
    typhoons = warning_repo.find_recent_typhoons(db, now)
    freshness = build_freshness(db, now)["weather_warning"]
    return {
        "base_time": now,
        "active": active_warnings(recent),
        "latest_title": recent[0].title if recent else None,  # 가장 최근 발표 원문
        "latest_issued_at": recent[0].issued_at if recent else None,
        "typhoons": [
            {"name": t.typ_name, "seq": t.typ_seq, "issued_at": t.issued_at, "location": t.location}
            for t in typhoons
        ],
        "stale": freshness["stale"],
        "last_success_at": freshness["last_success_at"],
    }
