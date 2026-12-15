# =============================================================================
# collectors/cctv.py : 제주시 월파 감시 CCTV 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15109165 제주특별자치도 제주시_월파 감시 CCTV 조회 서비스
#     요청 주소: https://apis.data.go.kr/6510000/waveoverCctvInfoService/getWaveoverCctvList
#     파라미터 : serviceKey(자동으로 붙음), pageNo, numOfRows
#     응답     : JSON, response > body > items > item (2026-12-11 기준 19건)
# - 흐름: API 호출(1번) → 손질 → jeju_cctv 테이블 통째로 교체 → collect_log 기록
#   (재시도·교체 저장·기록은 common.py 의 공통 함수가 처리)
# - 실행: (backend 폴더에서) python -m collectors.cctv
# - 수집 주기(예정): 하루 1번. 목록이 거의 바뀌지 않아서 자주 받을 필요가 없습니다.
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import JejuCctv  # 저장할 테이블 (jeju_cctv)
from collectors.common import extract_items, fetch_json, run_collector, to_decimal

API_NAME = "jeju_cctv"  # collect_log 에 남길 이름 = 테이블 이름
URL = "https://apis.data.go.kr/6510000/waveoverCctvInfoService/getWaveoverCctvList"
# 19건이라 한 번에 다 받도록 넉넉하게 100건 요청 → 호출 1번으로 끝남
PARAMS = {"pageNo": "1", "numOfRows": "100"}


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 jeju_cctv 테이블의 열 이름과 자료형에 맞게 손질합니다.

    - .get("키") : 키가 없어도 오류 대신 None 을 돌려줌
    - .strip()   : 앞뒤 공백 제거
    """
    return {
        "cctv_code": str(item["dataCd"]).strip(),  # 기본키라 없으면 오류(KeyError) → 수집 실패 처리
        "spot_name": str(item.get("spotNm") or "").strip(),
        "spot_type": (item.get("spotSe") or "").strip() or None,
        "latitude": to_decimal(item.get("laCrdnt")),
        "longitude": to_decimal(item.get("loCrdnt")),
        "stream_url": (item.get("cctvUrl") or "").strip() or None,
        "is_active": str(item.get("useYn", "")).strip().upper() == "Y",  # "Y" → True
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """API를 1번 불러서 손질한 행 목록을 돌려줍니다. (run_collector 가 호출)"""
    data = fetch_json(URL, PARAMS)
    return [clean(item, collected_at) for item in extract_items(data)]


def collect() -> int:
    """CCTV 목록을 수집해 jeju_cctv 를 교체합니다. 저장한 행 수를 돌려줍니다. (실패하면 0)"""
    return run_collector(API_NAME, JejuCctv, fetch_rows)


# 직접 실행할 때만 수집합니다. (다른 파일에서 import 할 때는 실행 안 됨)
if __name__ == "__main__":
    collect()
