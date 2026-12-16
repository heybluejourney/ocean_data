# =============================================================================
# collectors/tidebed.py : TideBED 지점별 예측 조위 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15156026 해양수산부 국립해양조사원_TideBED 예측 조위(1분)
#     요청 주소: https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService
#     파라미터 : lat(위도), lot(경도), reqDate(날짜 yyyyMMdd), min(간격 분), type=json
# - 흐름: coast_point 지점마다 1번씩 호출 → 손질 → tidebed_prediction 교체 → 기록
#   min=10 이면 하루 144건이 한 번에 옵니다. (numOfRows 최대 300 안에 들어감)
# - 지점은 coast_point 테이블(제주시 CCTV 19곳 + 해수욕장)에서 읽습니다.
#   좌표는 원래 위치가 아니라 "바다 쪽 좌표"(tide_lat, tide_lon)를 씁니다.
#   육지 좌표는 오류(resultCode 10)가 나서, coast_point 수집기가 미리 바다 쪽 점을 찾아 둡니다.
#   바다 쪽 좌표를 못 찾은 지점(tide_lat 이 NULL)은 건너뜁니다.
# - 실행 순서: cctv → coast_point → tidebed
# - 실행: (backend 폴더에서) python -m collectors.tidebed
# - 수집 주기(예정): 하루 1번 (예측값이라 하루 안에는 바뀌지 않음)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import CoastPoint, TidebedPrediction  # 지점 목록, 저장할 테이블 (tidebed_prediction)
from collectors.coast_point import read_points  # coast_point 지점 목록 읽기
from collectors.common import (
    CALL_INTERVAL, CollectError, extract_items, fetch_json, parse_kst, run_collector, to_float,
)

API_NAME = "tidebed_prediction"
URL = "https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService"
INTERVAL_MIN = "10"  # 예측 간격(분)


def clean(item: dict, point: CoastPoint, collected_at: datetime) -> dict:
    """API 응답 1건을 tidebed_prediction 의 열 이름과 자료형에 맞게 손질합니다.

    - 좌표는 응답의 lat/lot(기준 관측소 좌표)이 아니라 "우리가 요청한 바다 쪽 좌표"를 넣습니다.
    - 시각은 slctdDt(선택 지점 시각), 조위는 slctdHgt(선택 지점 조위, 문자열 "202")를 씁니다.
    """
    return {
        "point_id": point.point_id,
        "point_name": point.name,
        "predicted_at": parse_kst(item["slctdDt"]),
        "latitude": point.tide_lat,
        "longitude": point.tide_lon,
        "tide_level": to_float(item.get("slctdHgt")),
        "ref_station": (item.get("obsvtrNm") or "").strip() or None,
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """coast_point 지점마다 오늘 예측 조위를 받아 손질한 행 목록을 돌려줍니다."""
    today = collected_at.strftime("%Y%m%d")
    # 바다 쪽 좌표가 있는 지점만 (리스트 컴프리헨션: 조건에 맞는 것만 골라 새 리스트 만들기)
    points = [p for p in read_points() if p.tide_lat is not None]
    if not points:
        raise CollectError("바다 쪽 좌표(tide_lat)가 있는 지점이 없습니다.")

    rows = []
    for i, point in enumerate(points):
        if i:
            time.sleep(CALL_INTERVAL)
        data = fetch_json(URL, {
            "lat": f"{point.tide_lat:.4f}", "lot": f"{point.tide_lon:.4f}",  # Decimal → "33.5230"
            "reqDate": today, "min": INTERVAL_MIN,
            "type": "json", "pageNo": "1", "numOfRows": "300",
        })
        items = extract_items(data)
        print(f"  {point.name}: {len(items)}건")
        rows.extend(clean(item, point, collected_at) for item in items)
    return rows


def collect() -> int:
    """coast_point 지점의 오늘 TideBED 예측 조위를 수집해 tidebed_prediction 을 교체합니다."""
    return run_collector(API_NAME, TidebedPrediction, fetch_rows)


if __name__ == "__main__":
    collect()
