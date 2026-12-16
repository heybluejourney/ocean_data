# =============================================================================
# collectors/coast_point.py : 해안 지점 목록(coast_point) 만들기
# -----------------------------------------------------------------------------
# - TideBED·ROMS 수집기가 읽을 "지점 목록표"를 만듭니다. (models/coast_point.py)
# - 지점 출처
#     1) jeju_cctv 테이블   : 제주시 월파 감시 CCTV 19곳의 위도·경도 (cctv 수집기가 받아 둔 값)
#     2) BEACH_POINTS       : collectors/jeju_points.py 에 직접 적은 해수욕장 (서귀포시 포함)
# - TideBED용 바다 쪽 좌표(tide_lat, tide_lon) 찾기
#     TideBED는 육지 좌표면 오류(resultCode 10)가 납니다. CCTV는 해안가 땅 위라서 원래 좌표로는 안 됩니다.
#     그래서 원래 좌표 → 0.005° 떨어진 8방향 → 0.01° … 0.03° 순서로 호출해 보고, 처음 성공한 점을 씁니다.
#     새 지점이 생기거나 원래 좌표가 바뀐 지점만 찾습니다.
#     → 처음 한 번은 약 40번 호출, 그 뒤로는 CCTV 목록이 바뀌지 않으면 0번입니다.
# - 저장 방식: 다른 수집기와 달리 "통째로 교체"하지 않고, 바뀐 지점만 고칩니다.
#     · 새 지점      → INSERT (바다 쪽 좌표를 찾아서)
#     · 좌표가 바뀜  → UPDATE (바다 쪽 좌표를 다시 찾아서)
#     · 이름만 바뀜  → UPDATE (호출 없음)
#     · 사라진 지점  → DELETE (jeju_cctv 나 BEACH_POINTS 에서 빠진 지점)
#     · 그대로       → 아무것도 안 함
#   CCTV 목록은 거의 바뀌지 않으므로 대부분은 "변경 없음"으로 끝나고 DB에 쓰는 것이 없습니다.
#   (단, 변경이 없어도 collect_log 에는 "확인했고 성공"이라고 기록합니다)
# - 흐름: jeju_cctv 읽기 + BEACH_POINTS → 저장된 coast_point 와 비교
#         → (새·바뀐 지점만) 바다 쪽 좌표 찾기 → 바뀐 행만 한 트랜잭션으로 저장 → 기록
# - 실행 순서: cctv 수집기 다음에 실행합니다. 그 뒤에 tidebed, roms 수집기를 실행합니다.
#       python -m collectors.cctv → python -m collectors.coast_point → python -m collectors.tidebed / roms
# - 실행: (backend 폴더에서) python -m collectors.coast_point
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 jeju_cctv, coast_point 읽기
# =============================================================================

# --- 기본 내장 모듈 ---
import math  # math.hypot : 대각선 방향의 길이를 맞추려고 (√(a² + b²))
import time  # 호출 사이 쉬기
from decimal import Decimal  # 오차 없는 소수 (위도·경도)

# --- 외부 라이브러리 ---
from sqlalchemy import select

# --- 우리 프로젝트 모듈 ---
from app.core.database import SessionLocal
from app.models import CoastPoint, JejuCctv
from collectors.common import (
    CALL_INTERVAL, CollectError, _mask, _write_log, extract_items, fetch_json, now_kst,
)
from collectors.jeju_points import BEACH_POINTS, TIDE_SEARCH_DIRECTIONS, TIDE_SEARCH_RADII

API_NAME = "coast_point"
TIDEBED_URL = "https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService"


def tidebed_works(lat: float, lon: float, req_date: str) -> bool:
    """이 좌표로 TideBED를 부를 수 있으면 True, 육지라서 오류(resultCode 10)가 나면 False.

    - 1건(numOfRows=1)만 받아서 확인합니다.
    - 접속 실패·호출 한도 초과 같은 "다른" 오류는 그대로 올려 보냅니다.
      (그걸 "육지"로 잘못 판단해서 NULL 을 저장하면 안 되니까요)
    """
    time.sleep(CALL_INTERVAL)
    try:
        data = fetch_json(TIDEBED_URL, {
            "lat": f"{lat:.4f}", "lot": f"{lon:.4f}", "reqDate": req_date, "min": "60",
            "type": "json", "pageNo": "1", "numOfRows": "1",
        })
    except CollectError as e:
        if "resultCode=10" in str(e):  # 10 = INVALID_REQUEST_PARAMETER (육지 좌표)
            return False
        raise
    return bool(extract_items(data))


def find_tide_point(lat: Decimal, lon: Decimal, req_date: str) -> tuple[Decimal, Decimal] | tuple[None, None]:
    """원래 좌표 주변에서 TideBED가 받아지는 바다 쪽 좌표를 찾아 (위도, 경도)로 돌려줍니다.

    - 가까운 곳부터: 반경 0(원래 좌표) → 0.005° 8방향 → 0.01° 8방향 → … → 0.03° 8방향
    - 대각선(북동 등)은 (1, 1) 방향이라 그대로 곱하면 √2 배 멀어지므로,
      math.hypot 으로 나눠서 어느 방향이든 같은 거리가 되게 합니다.
    - 끝까지 못 찾으면 (None, None) → 그 지점은 TideBED를 받지 않습니다.
    """
    lat0, lon0 = float(lat), float(lon)
    for radius in TIDE_SEARCH_RADII:
        # 반경 0 은 방향이 의미 없으므로 원래 좌표 한 번만 시험
        directions = [(0, 0)] if radius == 0 else TIDE_SEARCH_DIRECTIONS
        for dy, dx in directions:
            step = radius / math.hypot(dy, dx) if radius else 0
            y, x = lat0 + dy * step, lon0 + dx * step
            if tidebed_works(y, x, req_date):
                # 4자리로 반올림 (≈ 10m 단위, 실제로 호출한 좌표와 같게)
                return Decimal(f"{y:.4f}"), Decimal(f"{x:.4f}")
    return None, None


def load_candidates() -> list[dict]:
    """jeju_cctv 와 BEACH_POINTS 에서 지점 후보 목록을 만듭니다. (바다 쪽 좌표는 아직 없음)"""
    with SessionLocal() as s:
        # select(모델) : SELECT * FROM 테이블. .scalars() → 모델 객체 목록
        cctvs = s.scalars(select(JejuCctv).order_by(JejuCctv.cctv_code)).all()
    if not cctvs:
        # cctv 수집기를 아직 안 돌렸거나 실패한 경우. 빈 목록으로 교체하면 TideBED·ROMS 지점이 사라지므로 실패 처리
        raise CollectError("jeju_cctv 가 비어 있습니다. 먼저 python -m collectors.cctv 를 실행하세요.")

    points = []
    for c in cctvs:
        if c.latitude is None or c.longitude is None:  # 좌표가 없는 CCTV는 건너뜀
            print(f"  CCTV {c.cctv_code} {c.spot_name}: 좌표 없음, 건너뜀")
            continue
        points.append({
            "point_id": f"cctv_{c.cctv_code}",
            "name": c.spot_name,
            "city": "제주시",  # 제주시 월파 감시 CCTV API 라서 모두 제주시 (우도·추자도 포함)
            "source": "cctv",
            "source_code": c.cctv_code,
            "latitude": c.latitude,
            "longitude": c.longitude,
        })
    # .items() → (이름, (위도, 경도, 행정시)) 쌍
    for name, (lat, lon, city) in BEACH_POINTS.items():
        points.append({
            "point_id": f"beach_{name}",
            "name": name,
            "city": city,
            "source": "beach",
            "source_code": None,
            "latitude": Decimal(lat),
            "longitude": Decimal(lon),
        })
    return points


# 비교할 열: 이 값들이 저장된 행과 다르면 "바뀐 지점"으로 봅니다.
INFO_COLUMNS = ["name", "city", "source", "source_code"]  # 바뀌어도 바다 쪽 좌표는 다시 안 찾음
COORD_COLUMNS = ["latitude", "longitude"]  # 바뀌면 바다 쪽 좌표를 다시 찾음


def plan_changes(points: list[dict], saved: dict[str, CoastPoint]) -> tuple[list, list, list]:
    """후보 지점과 저장된 지점을 비교해 (새 지점, 바뀐 지점, 사라진 지점 ID) 를 돌려줍니다.

    - 바뀐 지점은 (후보 dict, 좌표가 바뀌었는지 True/False) 쌍으로 돌려줍니다.
    - Decimal 끼리 비교하므로 33.517967 == 33.517967 처럼 정확히 같아야 "그대로"입니다.
    """
    added, changed = [], []
    for p in points:
        old = saved.get(p["point_id"])
        if old is None:
            added.append(p)
            continue
        # getattr(객체, "열 이름") : 열 이름(문자열)으로 그 객체의 값을 꺼냄
        coord_moved = any(getattr(old, c) != p[c] for c in COORD_COLUMNS)
        info_changed = any(getattr(old, c) != p[c] for c in INFO_COLUMNS)
        if coord_moved or info_changed:
            changed.append((p, coord_moved))
    # 집합(set) 빼기 : 저장돼 있지만 이번 후보에는 없는 ID
    removed = sorted(set(saved) - {p["point_id"] for p in points})
    return added, changed, removed


def collect() -> int:
    """coast_point 를 바뀐 지점만 고칩니다. 지금 지점 수를 돌려줍니다. (실패하면 0)

    다른 수집기는 run_collector(통째로 교체)를 쓰지만, 이 수집기는 바뀐 행만 고치므로 흐름을 직접 씁니다.
    순서는 같습니다: DB를 건드리기 전에 호출을 모두 끝내고 → 한 트랜잭션으로 저장 + 기록.
    """
    attempted_at = now_kst()
    print(f"[{API_NAME}] 확인 시작 {attempted_at:%Y-%m-%d %H:%M:%S}")
    try:
        points = load_candidates()
        with SessionLocal() as s:
            saved = {p.point_id: p for p in s.scalars(select(CoastPoint))}
        added, changed, removed = plan_changes(points, saved)

        # 1) 새 지점·좌표가 바뀐 지점만 바다 쪽 좌표 찾기 (API 호출). 아직 DB는 건드리지 않음
        req_date = attempted_at.strftime("%Y%m%d")
        to_search = added + [p for p, coord_moved in changed if coord_moved]
        for p in to_search:
            p["tide_lat"], p["tide_lon"] = find_tide_point(p["latitude"], p["longitude"], req_date)
            where = f"({p['tide_lat']}, {p['tide_lon']})" if p["tide_lat"] is not None else "못 찾음 (TideBED 받지 않음)"
            print(f"  {p['name']}: 바다 쪽 좌표 {where}")

        # 2) 바뀐 것만 한 트랜잭션으로 저장. 중간에 오류가 나면 전부 취소(rollback)되어 그대로 남음
        with SessionLocal() as s, s.begin():
            for p in added:
                s.add(CoastPoint(**p, collected_at=attempted_at))  # **p : dict 를 이름=값 인자로 풀어 넣기
            for p, coord_moved in changed:
                row = s.get(CoastPoint, p["point_id"])
                columns = INFO_COLUMNS + (COORD_COLUMNS + ["tide_lat", "tide_lon"] if coord_moved else [])
                for c in columns:
                    setattr(row, c, p[c])  # setattr(객체, "열 이름", 값) : 열 이름으로 값 바꾸기
                row.collected_at = attempted_at  # 이 지점을 마지막으로 바꾼 시각
            for point_id in removed:
                s.delete(s.get(CoastPoint, point_id))
            _write_log(API_NAME, attempted_at, ok=True, row_count=len(points), session=s)

        if added or changed or removed:
            print(f"[{API_NAME}] 성공: 추가 {len(added)} · 변경 {len(changed)} · 삭제 {len(removed)} "
                  f"(지금 {len(points)}곳, 바다 쪽 좌표 호출 {len(to_search)}곳)")
        else:
            print(f"[{API_NAME}] 성공: 변경 없음 (지금 {len(points)}곳, DB 쓰기·API 호출 없음)")
        return len(points)

    except Exception as e:  # noqa: BLE001  ← 어떤 오류든 기록을 남기려고 넓게 잡음 (run_collector 와 같음)
        message = str(e) if isinstance(e, CollectError) else _mask(f"{type(e).__name__}: {e}")
        _write_log(API_NAME, attempted_at, ok=False, error=message)
        print(f"[{API_NAME}] 실패: {message} (기존 데이터 유지)")
        return 0


def read_points() -> list[CoastPoint]:
    """저장된 coast_point 지점 목록을 돌려줍니다. (tidebed·roms 수집기가 씀)

    - 비어 있으면 CollectError → 그 수집기는 실패로 기록되고 기존 데이터는 그대로 남습니다.
    """
    with SessionLocal() as s:
        points = s.scalars(select(CoastPoint).order_by(CoastPoint.point_id)).all()
    if not points:
        raise CollectError("coast_point 가 비어 있습니다. 먼저 python -m collectors.coast_point 를 실행하세요.")
    return list(points)


if __name__ == "__main__":
    collect()
