# =============================================================================
# collectors/short_forecast.py : 기상청 단기예보 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15084084 기상청_단기예보 조회서비스
#     요청 주소: https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst
#     파라미터 : base_date·base_time(발표 일시), nx·ny(격자), dataType=JSON
# - 흐름: 가장 최근 발표 시각 고르기 → 제주시·서귀포시 격자 2곳 호출 → 손질 → short_forecast 교체 → 기록
#   최신 발표가 아직 안 올라왔으면(NO_DATA) 그 전 발표로 한 번씩 거슬러 올라갑니다.
# - 실행: (backend 폴더에서) python -m collectors.short_forecast
# - 수집 주기(예정): 발표마다 (하루 8번, 02·05·08·11·14·17·20·23시 + 약 10분)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time  # 호출 사이 쉬기
from datetime import datetime

# --- 우리 프로젝트 모듈 ---
from app.models import ShortForecast  # 저장할 테이블 (short_forecast)
from collectors.common import (
    CALL_INTERVAL, SHORT_BASE_HOURS, CollectError, extract_items, fetch_json,
    parse_compact_kst, recent_base_times, run_collector, to_float,
)
from collectors.jeju_points import SHORT_FCST_GRIDS  # 제주시·서귀포시 격자

API_NAME = "short_forecast"
URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"

# 격자 1곳당 약 835건이 옵니다. 한 번에 다 받도록 넉넉하게 잡습니다.
NUM_OF_ROWS = "1500"


def _request(base: datetime, nx: int, ny: int) -> list[dict]:
    """발표 시각 base, 격자 (nx, ny)의 예보를 받아 item 목록을 돌려줍니다. 없으면 빈 목록."""
    data = fetch_json(URL, {
        "dataType": "JSON", "pageNo": "1", "numOfRows": NUM_OF_ROWS,
        "base_date": base.strftime("%Y%m%d"),  # 예: 20261215
        "base_time": base.strftime("%H%M"),    # 예: 1100
        "nx": str(nx), "ny": str(ny),
    })
    return extract_items(data)


# 강수량(PCP)·신적설(SNO)은 숫자 대신 글자로 오는 값이 있습니다. (2026-12-15 실제 응답)
#   "강수없음", "적설없음" → 0.0
#   "1.0mm", "20.0mm", "1.0cm" → 단위를 떼고 숫자
#   "1mm 미만", "1cm 미만"   → 정확한 숫자가 아니므로 None (원본은 fcst_value 에 남음)
NO_AMOUNT_WORDS = {"강수없음", "적설없음"}


def to_number(value: str) -> float | None:
    """예보 값 문자열을 숫자로 바꿉니다. 바꿀 수 없으면 None."""
    if value in NO_AMOUNT_WORDS:
        return 0.0
    if "미만" in value:
        return None
    # removesuffix : 끝에 그 글자가 있으면 떼어 냄 (없으면 그대로)
    return to_float(value.removesuffix("mm").removesuffix("cm"))


def clean(item: dict, area_name: str, collected_at: datetime) -> dict:
    """API 응답 1건을 short_forecast 의 열 이름과 자료형에 맞게 손질합니다."""
    value = str(item.get("fcstValue", "")).strip()
    return {
        "nx": int(item["nx"]),
        "ny": int(item["ny"]),
        # 날짜("20261215")와 시각("1200")을 이어 붙여 한 번에 시각으로 바꿈
        "forecast_at": parse_compact_kst(f"{item['fcstDate']}{item['fcstTime']}"),
        "category": item["category"],
        "area_name": area_name,
        "fcst_value": value,
        "value_num": to_number(value),  # "강수없음" → 0.0, "1.0mm" → 1.0, "1mm 미만" → None
        "base_at": parse_compact_kst(f"{item['baseDate']}{item['baseTime']}"),
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """최근 발표의 제주시·서귀포시 단기예보를 받아 손질한 행 목록을 돌려줍니다."""
    grids = list(SHORT_FCST_GRIDS.items())  # [("제주시", (52, 38)), ("서귀포시", (52, 33))]
    first_name, (first_nx, first_ny) = grids[0]

    # 1) 첫 번째 격자로 "받을 수 있는 최신 발표"를 찾습니다. (최근 3개 발표까지 시도)
    base = None
    items = []
    for candidate in recent_base_times(collected_at, SHORT_BASE_HOURS, delay_minutes=15, count=3):
        items = _request(candidate, first_nx, first_ny)
        print(f"  발표 {candidate:%m-%d %H:%M} {first_name}: {len(items)}건")
        if items:
            base = candidate
            break
        time.sleep(CALL_INTERVAL)
    if base is None:
        raise CollectError("최근 발표 3개 모두 NO_DATA 입니다.")

    rows = [clean(item, first_name, collected_at) for item in items]

    # 2) 나머지 격자는 같은 발표 시각으로 받습니다. (격자마다 발표 시각이 다르면 비교하기 어려움)
    for name, (nx, ny) in grids[1:]:
        time.sleep(CALL_INTERVAL)
        items = _request(base, nx, ny)
        print(f"  발표 {base:%m-%d %H:%M} {name}: {len(items)}건")
        if not items:
            # 한 곳만 비면 섞인 데이터가 되므로 전체를 실패로 처리 (기존 데이터 유지)
            raise CollectError(f"{name}({nx},{ny}) 격자가 0건입니다.")
        rows.extend(clean(item, name, collected_at) for item in items)
    return rows


def collect() -> int:
    """제주시·서귀포시 단기예보를 수집해 short_forecast 를 교체합니다."""
    return run_collector(API_NAME, ShortForecast, fetch_rows)


if __name__ == "__main__":
    collect()
