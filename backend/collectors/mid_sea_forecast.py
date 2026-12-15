# =============================================================================
# collectors/mid_sea_forecast.py : 기상청 중기해상예보 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15059468 기상청_중기예보 조회서비스 (getMidSeaFcst)
#     요청 주소: https://apis.data.go.kr/1360000/MidFcstInfoService/getMidSeaFcst
#     파라미터 : regId(해역 코드), tmFc(발표 시각 yyyyMMddHHmm), dataType=JSON
# - 흐름: 최근 발표 찾기 → 가로 형식(wf5Am, wh5AAm ...)을 세로 형식(날짜 × 시간대)으로 펼치기
#         → mid_sea_forecast 교체 → 기록
# - 실행: (backend 폴더에서) python -m collectors.mid_sea_forecast
# - 수집 주기(예정): 발표마다 (하루 2번, 06·18시)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time
from datetime import datetime, timedelta

# --- 우리 프로젝트 모듈 ---
from app.models import MidSeaForecast  # 저장할 테이블 (mid_sea_forecast)
from collectors.common import CALL_INTERVAL, fetch_latest_mid, run_collector, to_float
from collectors.jeju_points import MID_SEA_REGIONS  # 제주도 해상

API_NAME = "mid_sea_forecast"
URL = "https://apis.data.go.kr/1360000/MidFcstInfoService/getMidSeaFcst"

# 펼치는 규칙: (며칠 뒤, 시간대, 날씨 열 이름, 최저 파고 열, 최고 파고 열)
#   5~7일 뒤는 오전·오후로 나뉘고 (wf5Am / wh5AAm / wh5BAm),
#   8~10일 뒤는 하루 하나입니다 (wf8 / wh8A / wh8B).
LAYOUT = []
for d in (5, 6, 7):
    LAYOUT.append((d, "am", f"wf{d}Am", f"wh{d}AAm", f"wh{d}BAm"))
    LAYOUT.append((d, "pm", f"wf{d}Pm", f"wh{d}APm", f"wh{d}BPm"))
for d in (8, 9, 10):
    LAYOUT.append((d, "day", f"wf{d}", f"wh{d}A", f"wh{d}B"))


def clean(item: dict, reg_id: str, issued_at: datetime, collected_at: datetime) -> list[dict]:
    """응답 1건(가로 형식)을 날짜 × 시간대 행 여러 개(세로 형식)로 펼칩니다."""
    rows = []
    for days_after, period, wf_key, min_key, max_key in LAYOUT:
        weather = (item.get(wf_key) or "").strip() or None
        wave_min, wave_max = to_float(item.get(min_key)), to_float(item.get(max_key))
        if weather is None and wave_min is None and wave_max is None:
            continue  # 그 날짜 값이 하나도 없으면 행을 만들지 않음
        rows.append({
            "reg_id": reg_id,
            # 발표일 + N일 = 예보 대상 날짜 (.date() : 시각을 떼고 날짜만)
            "forecast_date": (issued_at + timedelta(days=days_after)).date(),
            "period": period,
            "reg_name": MID_SEA_REGIONS[reg_id],
            "days_after": days_after,
            "weather": weather,
            "wave_min": wave_min,
            "wave_max": wave_max,
            "issued_at": issued_at,
            "collected_at": collected_at,
        })
    return rows


def fetch_rows(collected_at: datetime) -> list[dict]:
    """제주도 해상의 최근 중기해상예보를 받아 펼친 행 목록을 돌려줍니다."""
    rows = []
    for i, reg_id in enumerate(MID_SEA_REGIONS):
        if i:
            time.sleep(CALL_INTERVAL)
        issued_at, item = fetch_latest_mid(URL, reg_id, collected_at)
        rows.extend(clean(item, reg_id, issued_at, collected_at))
    return rows


def collect() -> int:
    """중기해상예보를 수집해 mid_sea_forecast 를 교체합니다."""
    return run_collector(API_NAME, MidSeaForecast, fetch_rows)


if __name__ == "__main__":
    collect()
