# =============================================================================
# collectors/mid_temperature.py : 기상청 중기기온예보 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15059468 기상청_중기예보 조회서비스 (getMidTa)
#     요청 주소: https://apis.data.go.kr/1360000/MidFcstInfoService/getMidTa
#     파라미터 : regId(지역 코드), tmFc(발표 시각), dataType=JSON
#   ※ 같은 API가 기상청 API허브에도 있지만(예비 경로), 공공데이터포털에서 정상이라 이쪽을 씁니다.
# - 흐름: 제주·서귀포 2곳 × 최근 발표 찾기 → 가로 형식(taMin5 ...)을 날짜별 행으로 펼치기
#         → mid_temperature 교체 → 기록
# - 실행: (backend 폴더에서) python -m collectors.mid_temperature
# - 수집 주기(예정): 발표마다 (하루 2번, 06·18시)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time
from datetime import datetime, timedelta

# --- 우리 프로젝트 모듈 ---
from app.models import MidTemperature  # 저장할 테이블 (mid_temperature)
from collectors.common import CALL_INTERVAL, fetch_latest_mid, run_collector, to_float
from collectors.jeju_points import MID_TA_REGIONS  # 제주, 서귀포

API_NAME = "mid_temperature"
URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidTa"

DAYS = range(5, 11)  # 5~10일 뒤 (range 는 끝 숫자를 포함하지 않으므로 11)


def clean(item: dict, reg_id: str, issued_at: datetime, collected_at: datetime) -> list[dict]:
    """응답 1건(가로 형식)을 날짜별 행 6개(5~10일 뒤)로 펼칩니다."""
    rows = []
    for d in DAYS:
        ta_min, ta_max = to_float(item.get(f"taMin{d}")), to_float(item.get(f"taMax{d}"))
        if ta_min is None and ta_max is None:
            continue
        rows.append({
            "reg_id": reg_id,
            "forecast_date": (issued_at + timedelta(days=d)).date(),
            "reg_name": MID_TA_REGIONS[reg_id],
            "days_after": d,
            "ta_min": ta_min,
            "ta_min_low": to_float(item.get(f"taMin{d}Low")),
            "ta_min_high": to_float(item.get(f"taMin{d}High")),
            "ta_max": ta_max,
            "ta_max_low": to_float(item.get(f"taMax{d}Low")),
            "ta_max_high": to_float(item.get(f"taMax{d}High")),
            "issued_at": issued_at,
            "collected_at": collected_at,
        })
    return rows


def fetch_rows(collected_at: datetime) -> list[dict]:
    """제주·서귀포의 최근 중기기온예보를 받아 펼친 행 목록을 돌려줍니다."""
    rows = []
    for i, reg_id in enumerate(MID_TA_REGIONS):
        if i:
            time.sleep(CALL_INTERVAL)
        issued_at, item = fetch_latest_mid(URL, reg_id, collected_at)
        rows.extend(clean(item, reg_id, issued_at, collected_at))
    return rows


def collect() -> int:
    """중기기온예보를 수집해 mid_temperature 를 교체합니다."""
    return run_collector(API_NAME, MidTemperature, fetch_rows)


if __name__ == "__main__":
    collect()
