# =============================================================================
# collectors/tidebed.py : TideBED 지점별 예측 조위 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15156026 해양수산부 국립해양조사원_TideBED 예측 조위(1분)
#     요청 주소: https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService
#     파라미터 : lat(위도), lot(경도), reqDate(날짜 yyyyMMdd), min(간격 분), type=json
# - 흐름: 지점 4곳(애월, 협재, 함덕, 중문) × 1번씩 = 4번 호출 → 손질 → tidebed_prediction 교체 → 기록
#   min=10 이면 하루 144건이 한 번에 옵니다. (numOfRows 최대 300 안에 들어감)
# - 지점 좌표는 collectors/jeju_points.py 의 TIDEBED_POINTS 에 있습니다.
#   육지에 가까운 좌표는 오류(resultCode 10)가 나므로, 지점을 더할 때는 먼저 호출해서 확인합니다.
# - 실행: (backend 폴더에서) python -m collectors.tidebed
# - 수집 주기(예정): 하루 1번 (예측값이라 하루 안에는 바뀌지 않음)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import TidebedPrediction  # 저장할 테이블 (tidebed_prediction)
from collectors.common import (
    CALL_INTERVAL, extract_items, fetch_json, parse_kst, run_collector, to_decimal, to_float,
)
from collectors.jeju_points import TIDEBED_POINTS  # 지점 이름: (위도, 경도)

API_NAME = "tidebed_prediction"
URL = "https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService"
INTERVAL_MIN = "10"  # 예측 간격(분)


def clean(item: dict, point_name: str, lat: str, lot: str, collected_at: datetime) -> dict:
    """API 응답 1건을 tidebed_prediction 의 열 이름과 자료형에 맞게 손질합니다.

    - 좌표는 응답의 lat/lot(기준 관측소 좌표)이 아니라 "우리가 요청한 지점 좌표"를 넣습니다.
    - 시각은 slctdDt(선택 지점 시각), 조위는 slctdHgt(선택 지점 조위, 문자열 "202")를 씁니다.
    """
    return {
        "point_name": point_name,
        "predicted_at": parse_kst(item["slctdDt"]),
        "latitude": to_decimal(lat),
        "longitude": to_decimal(lot),
        "tide_level": to_float(item.get("slctdHgt")),
        "ref_station": (item.get("obsvtrNm") or "").strip() or None,
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """지점 4곳의 오늘 예측 조위를 받아 손질한 행 목록을 돌려줍니다."""
    today = collected_at.strftime("%Y%m%d")
    rows = []
    # .items() : dict 의 (키, 값) 쌍을 하나씩 꺼냄. 값 (위도, 경도)는 lat, lot 두 변수로 나눠 받음
    for i, (point_name, (lat, lot)) in enumerate(TIDEBED_POINTS.items()):
        if i:
            time.sleep(CALL_INTERVAL)
        data = fetch_json(URL, {
            "lat": lat, "lot": lot, "reqDate": today, "min": INTERVAL_MIN,
            "type": "json", "pageNo": "1", "numOfRows": "300",
        })
        items = extract_items(data)
        print(f"  {point_name}: {len(items)}건")
        rows.extend(clean(item, point_name, lat, lot, collected_at) for item in items)
    return rows


def collect() -> int:
    """지점 4곳의 오늘 TideBED 예측 조위를 수집해 tidebed_prediction 을 교체합니다."""
    return run_collector(API_NAME, TidebedPrediction, fetch_rows)


if __name__ == "__main__":
    collect()
