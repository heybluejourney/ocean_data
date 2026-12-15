# =============================================================================
# collectors/tide_observation.py : 조위관측소 오늘 관측값 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15155508 해양수산부 국립해양조사원_조위관측소 최신 관측데이터
#     요청 주소: https://apis.data.go.kr/1192136/dtRecent/GetDTRecentApiService
#     파라미터 : obsCode(관측소), reqDate(날짜 yyyyMMdd), min(간격 분), type=json, numOfRows(최대 300)
# - 흐름: 제주 관측소 5곳 × 1번씩 = 5번 호출 → 손질 → tide_observation 통째로 교체 → collect_log 기록
#   reqDate=오늘, min=10 이면 오늘 0시부터 지금까지 10분 간격(최대 144건)이 한 번에 옵니다.
#   → 서버를 오후에 늦게 켜도 오늘 하루 그래프를 그릴 수 있습니다.
# - 5곳 중 한 곳이라도 실패하면 전체를 실패로 처리하고 기존 데이터를 유지합니다.
#   (일부 관측소만 새 데이터로 바뀌어 화면이 뒤섞이지 않게)
# - 실행: (backend 폴더에서) python -m collectors.tide_observation
# - 수집 주기(예정): 1시간마다
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import TideObservation  # 저장할 테이블 (tide_observation)
from collectors.common import (
    CALL_INTERVAL, extract_items, fetch_json, parse_kst, run_collector, to_decimal, to_float,
)
from collectors.jeju_points import TIDE_STATIONS  # 제주 관측소 5곳

API_NAME = "tide_observation"
URL = "https://apis.data.go.kr/1192136/dtRecent/GetDTRecentApiService"
INTERVAL_MIN = "10"  # 관측값 간격(분). 1이면 하루 1,440건이라 5페이지가 필요해서 10분으로 정함


def clean(item: dict, obs_code: str, collected_at: datetime) -> dict:
    """API 응답 1건을 tide_observation 의 열 이름과 자료형에 맞게 손질합니다."""
    return {
        "obs_code": obs_code,  # 응답에는 코드가 없어서 요청할 때 쓴 코드를 넣음
        "observed_at": parse_kst(item["obsrvnDt"]),
        "obs_name": (item.get("obsvtrNm") or TIDE_STATIONS[obs_code]).strip(),
        "latitude": to_decimal(item.get("lat")),
        "longitude": to_decimal(item.get("lot")),
        "water_temp": to_float(item.get("wtem")),
        "air_temp": to_float(item.get("artmp")),
        "air_pressure": to_float(item.get("atmpr")),
        "wind_dir": to_float(item.get("wndrct")),
        "wind_speed": to_float(item.get("wspd")),
        "wind_gust": to_float(item.get("maxMmntWspd")),
        "tide_level": to_float(item.get("bscTdlvHgt")),
        "salinity": to_float(item.get("slntQty")),
        "current_dir": to_float(item.get("crdir")),
        "current_speed": to_float(item.get("crsp")),
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """관측소 5곳의 오늘 관측값을 받아 손질한 행 목록을 돌려줍니다."""
    today = collected_at.strftime("%Y%m%d")  # strftime : datetime → "20261211" 형식 문자열
    rows = []
    for i, obs_code in enumerate(TIDE_STATIONS):  # enumerate : 순번(i)과 값을 함께 꺼냄
        if i:  # 첫 번째가 아니면 잠깐 쉬고 호출 (초당 호출 제한 대비)
            time.sleep(CALL_INTERVAL)
        data = fetch_json(URL, {
            "obsCode": obs_code, "reqDate": today, "min": INTERVAL_MIN,
            "type": "json", "pageNo": "1", "numOfRows": "300",
        })
        items = extract_items(data)
        print(f"  {TIDE_STATIONS[obs_code]}({obs_code}): {len(items)}건")
        rows.extend(clean(item, obs_code, collected_at) for item in items)
    return rows


def collect() -> int:
    """제주 관측소 5곳의 오늘 관측값을 수집해 tide_observation 을 교체합니다."""
    return run_collector(API_NAME, TideObservation, fetch_rows)


if __name__ == "__main__":
    collect()
