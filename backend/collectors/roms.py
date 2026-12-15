# =============================================================================
# collectors/roms.py : ROMS 수치예측모델(예측 수온·해류) 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15142227 해양수산부 국립해양조사원_ROMS 수치예측모델 조회
#     요청 주소: https://apis.data.go.kr/1192136/roms/GetRomsApiService
#     파라미터 : ymin·ymax(위도 범위), xmin·xmax(경도 범위), type=json(필수), pageNo, numOfRows(최대 300)
# - 흐름: 제주 범위 전체를 300건씩 끝까지 받기(약 168번 호출) → 손질 → roms_forecast 통째로 교체 → 기록
#   오늘 00시부터 약 7일 뒤까지(178시간)의 예측이 옵니다.
# - 호출이 많아서 가장 오래 걸리는 수집기입니다. (호출 사이 0.3초씩 쉬어서 몇 분 걸림)
#   해역 범위는 collectors/jeju_points.py 의 ROMS_BBOX 에 있습니다. 넓히면 호출 수가 크게 늘어납니다.
# - 실행: (backend 폴더에서) python -m collectors.roms
# - 수집 주기(예정): 하루 1번
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import RomsForecast  # 저장할 테이블 (roms_forecast)
from collectors.common import fetch_all_pages, parse_kst, run_collector, to_decimal, to_float
from collectors.jeju_points import ROMS_BBOX  # 제주 해역 범위

API_NAME = "roms_forecast"
URL = "https://apis.data.go.kr/1192136/roms/GetRomsApiService"


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 roms_forecast 의 열 이름과 자료형에 맞게 손질합니다."""
    return {
        "predicted_at": parse_kst(item["predcDt"]),  # "2026-12-11 00:00:00" (초까지 있음)
        "latitude": to_decimal(item["lat"]),
        "longitude": to_decimal(item["lot"]),
        "water_temp": to_float(item.get("wtem")),
        "current_dir": to_float(item.get("crdir")),
        "current_speed": to_float(item.get("crsp")),
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """제주 범위의 ROMS 예측을 모든 페이지에서 받아 손질한 행 목록을 돌려줍니다."""
    items = fetch_all_pages(URL, {**ROMS_BBOX, "type": "json"})
    print(f"  받은 건수: {len(items):,}")  # :, → 천 단위 쉼표 (50,374)
    rows = [clean(item, collected_at) for item in items]

    # 기본키(예측 시각, 위도, 경도)가 겹치는 행이 있으면 INSERT 가 실패합니다.
    # 겹치는 행이 있으면 마지막 것만 남깁니다. (dict 는 같은 키를 넣으면 덮어씀)
    unique = {(r["predicted_at"], r["latitude"], r["longitude"]): r for r in rows}
    if len(unique) != len(rows):
        print(f"  기본키가 겹치는 {len(rows) - len(unique)}건 정리")
    return list(unique.values())


def collect() -> int:
    """제주 범위 ROMS 예측을 수집해 roms_forecast 를 교체합니다."""
    return run_collector(API_NAME, RomsForecast, fetch_rows)


if __name__ == "__main__":
    collect()
