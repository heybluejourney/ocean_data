# =============================================================================
# collectors/tide_forecast.py : 조석예보(만조·간조) 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15156018 해양수산부 국립해양조사원_조석예보(고, 저조)
#     요청 주소: https://apis.data.go.kr/1192136/tideFcstHghLw/GetTideFcstHghLwApiService
#     파라미터 : obsCode(관측소), reqDate(날짜 yyyyMMdd), type=json
# - 흐름: 제주 관측소 5곳 × (오늘, 내일) = 10번 호출 → 손질 → tide_forecast 통째로 교체 → 기록
#   하루 보통 4건(만조 2번, 간조 2번)이 옵니다.
# - 실행: (backend 폴더에서) python -m collectors.tide_forecast
# - 수집 주기(예정): 하루 1번 (예보라서 하루 안에는 바뀌지 않음)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime, timedelta  # timedelta(days=1) : 하루 뒤 날짜 계산

# --- 우리 프로젝트 모듈 ---
from app.models import TideForecast  # 저장할 테이블 (tide_forecast)
from collectors.common import (
    CALL_INTERVAL, extract_items, fetch_json, parse_kst, run_collector, to_decimal, to_float,
)
from collectors.jeju_points import TIDE_STATIONS  # 제주 관측소 5곳

API_NAME = "tide_forecast"
URL = "https://apis.data.go.kr/1192136/tideFcstHghLw/GetTideFcstHghLwApiService"

# extrSe 코드 → 만조 여부
#   2026-12-11~12 응답 비교로 정한 규칙: 1·3 = 고조(만조), 2·4 = 저조(간조)
#   모르는 코드가 오면 None (비워 둠)
HIGH_TIDE_CODES = {"1", "3"}
LOW_TIDE_CODES = {"2", "4"}


def _is_high_tide(code: str | None) -> bool | None:
    """extrSe 코드를 만조(True)·간조(False)로 바꿉니다. 모르는 코드면 None."""
    if code in HIGH_TIDE_CODES:
        return True
    if code in LOW_TIDE_CODES:
        return False
    return None


def clean(item: dict, obs_code: str, collected_at: datetime) -> dict:
    """API 응답 1건을 tide_forecast 의 열 이름과 자료형에 맞게 손질합니다."""
    code = str(item.get("extrSe") or "").strip() or None
    return {
        "obs_code": obs_code,
        "predicted_at": parse_kst(item["predcDt"]),
        "obs_name": (item.get("obsvtrNm") or TIDE_STATIONS[obs_code]).strip(),
        "latitude": to_decimal(item.get("lat")),
        "longitude": to_decimal(item.get("lot")),
        "tide_level": to_float(item.get("predcTdlvVl")),
        "extreme_code": code,
        "is_high_tide": _is_high_tide(code),
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """관측소 5곳의 오늘·내일 만조·간조 예보를 받아 손질한 행 목록을 돌려줍니다."""
    days = [collected_at, collected_at + timedelta(days=1)]  # 오늘, 내일
    rows = []
    first = True
    for obs_code in TIDE_STATIONS:
        for day in days:
            if not first:
                time.sleep(CALL_INTERVAL)
            first = False
            data = fetch_json(URL, {
                "obsCode": obs_code, "reqDate": day.strftime("%Y%m%d"),
                "type": "json", "pageNo": "1", "numOfRows": "300",
            })
            items = extract_items(data)
            print(f"  {TIDE_STATIONS[obs_code]}({obs_code}) {day:%m-%d}: {len(items)}건")
            rows.extend(clean(item, obs_code, collected_at) for item in items)
    return rows


def collect() -> int:
    """제주 관측소 5곳의 오늘·내일 조석예보를 수집해 tide_forecast 를 교체합니다."""
    return run_collector(API_NAME, TideForecast, fetch_rows)


if __name__ == "__main__":
    collect()
