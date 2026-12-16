# =============================================================================
# collectors/roms.py : ROMS 수치예측모델(예측 수온·해류) 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15142227 해양수산부 국립해양조사원_ROMS 수치예측모델 조회
#     요청 주소: https://apis.data.go.kr/1192136/roms/GetRomsApiService
#     파라미터 : ymin·ymax(위도 범위), xmin·xmax(경도 범위), type=json(필수), pageNo, numOfRows(최대 300)
# - 흐름: coast_point 지점마다 주변 작은 범위를 300건씩 끝까지 받기
#         → 손질 → roms_forecast 통째로 교체 → 기록
#   오늘 00시부터 약 7일 뒤까지(178시간)의 예측이 옵니다.
# - 왜 지점 주변만 받나요?
#   대시보드는 지도 없는 실시간 현황 화면이라, 관측소가 없는 해안 지점의 "지금 수온·유속"만 필요합니다.
#   제주 바다 전체(50,374건, 168번 호출, 약 1분 30초)를 받으면 대부분 화면에 쓰이지 않습니다.
# - 지점은 coast_point 테이블(제주시 CCTV 19곳 + 해수욕장)의 원래 좌표(latitude, longitude)를 씁니다.
#   범위는 collectors/jeju_points.py 의 ROMS_MARGINS 에 있습니다.
#   0.03° 안에 바다 격자가 없으면 0.05° 로 넓혀 다시 받습니다. (삼양검은모래해변)
#   그래도 없으면 그 지점만 건너뜁니다. (지점 하나 때문에 전체 수집이 실패하지 않게)
# - 실행 순서: cctv → coast_point → roms
# - 실행: (backend 폴더에서) python -m collectors.roms
# - 수집 주기(예정): 하루 1번
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime  # 수집 시각 자료형

# --- 우리 프로젝트 모듈 ---
from app.models import RomsForecast  # 저장할 테이블 (roms_forecast)
from collectors.coast_point import read_points  # coast_point 지점 목록 읽기
from collectors.common import (
    CALL_INTERVAL, CollectError, fetch_all_pages, parse_kst, run_collector, to_decimal, to_float,
)
from collectors.jeju_points import ROMS_MARGINS, roms_bbox  # 범위 후보, 지점 주변 범위 만들기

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
    """coast_point 지점마다 주변 ROMS 예측을 모든 페이지에서 받아 손질한 행 목록을 돌려줍니다."""
    rows = []
    skipped = []  # 범위를 넓혀도 바다 격자가 없어서 건너뛴 지점 이름
    for point in read_points():
        items = []
        # 좁은 범위부터 시험해서, 격자가 0개면 다음(더 넓은) 범위로 다시 받습니다.
        for margin in ROMS_MARGINS:
            time.sleep(CALL_INTERVAL)
            # 접속 실패 같은 오류는 예외가 그대로 올라가서 run_collector 가 기존 데이터를 지킵니다.
            items = fetch_all_pages(URL, {**roms_bbox(point.latitude, point.longitude, margin), "type": "json"})
            if items:
                break
        if not items:
            skipped.append(point.name)
            print(f"  {point.name}: ±{ROMS_MARGINS[-1]}° 안에 바다 격자 없음, 건너뜀")
            continue
        grids = {(i["lat"], i["lot"]) for i in items}  # 받은 격자점 (위도, 경도) 종류
        print(f"  {point.name}: ±{margin}° 격자 {len(grids)}개, {len(items):,}건")  # :, → 천 단위 쉼표
        rows += [clean(item, collected_at) for item in items]

    if skipped:
        print(f"  건너뛴 지점 {len(skipped)}곳: {', '.join(skipped)}")
    if not rows:
        raise CollectError("모든 지점 주변에 ROMS 격자가 없습니다.")

    # 기본키(예측 시각, 위도, 경도)가 겹치는 행이 있으면 INSERT 가 실패합니다.
    # 두 지점의 범위가 겹쳐서 같은 격자를 두 번 받으면 이런 일이 생깁니다.
    # 겹치는 행이 있으면 마지막 것만 남깁니다. (dict 는 같은 키를 넣으면 덮어씀)
    unique = {(r["predicted_at"], r["latitude"], r["longitude"]): r for r in rows}
    if len(unique) != len(rows):
        print(f"  기본키가 겹치는 {len(rows) - len(unique)}건 정리")
    return list(unique.values())


def collect() -> int:
    """coast_point 지점 주변 ROMS 예측을 수집해 roms_forecast 를 교체합니다."""
    return run_collector(API_NAME, RomsForecast, fetch_rows)


if __name__ == "__main__":
    collect()
