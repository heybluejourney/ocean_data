# =============================================================================
# collectors/weather_warning.py : 기상청 기상특보 목록 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15000415 기상청_기상특보 조회서비스 (getWthrWrnList)
#     요청 주소: https://apis.data.go.kr/1360000/WthrWrnInfoService/getWthrWrnList
#     파라미터 : stnId(발표 관서), fromTmFc·toTmFc(조회 기간 yyyyMMdd), dataType=JSON
# - 흐름: 제주지방기상청(184)의 최근 7일 특보 목록 1번 호출 → 손질 → weather_warning 교체 → 기록
#   특보가 하나도 없으면 NO_DATA(0건)가 정상이므로 allow_empty=True 로 저장합니다.
# - 실행: (backend 폴더에서) python -m collectors.weather_warning
# - 수집 주기(예정): 1시간마다
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta

# --- 우리 프로젝트 모듈 ---
from app.models import WeatherWarning  # 저장할 테이블 (weather_warning)
from collectors.common import extract_items, fetch_json, parse_compact_kst, run_collector
from collectors.jeju_points import WARNING_STN_ID  # 184 제주지방기상청

API_NAME = "weather_warning"
URL = "https://apis.data.go.kr/1360000/WthrWrnInfoService/getWthrWrnList"

# 며칠 전 발표까지 받을지. 오늘 포함 7일 (2026-12-15에 6일 전~오늘 조회가 정상인 것을 확인)
LOOKBACK_DAYS = 6


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 weather_warning 의 열 이름과 자료형에 맞게 손질합니다."""
    return {
        "stn_id": str(item["stnId"]),
        "issued_at": parse_compact_kst(item["tmFc"]),  # 202612151030 → 2026-12-15 10:30+09:00
        "tm_seq": int(item["tmSeq"]),
        "title": str(item.get("title") or "").strip(),
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """최근 7일 제주 기상특보 목록을 받아 손질한 행 목록을 돌려줍니다."""
    data = fetch_json(URL, {
        "dataType": "JSON", "pageNo": "1", "numOfRows": "300",
        "stnId": WARNING_STN_ID,
        "fromTmFc": (collected_at - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d"),
        "toTmFc": collected_at.strftime("%Y%m%d"),
    })
    items = extract_items(data)
    print(f"  제주(stnId={WARNING_STN_ID}) 최근 {LOOKBACK_DAYS + 1}일 특보: {len(items)}건")
    return [clean(item, collected_at) for item in items]


def collect() -> int:
    """제주 기상특보 목록을 수집해 weather_warning 을 교체합니다. (0건이어도 성공)"""
    return run_collector(API_NAME, WeatherWarning, fetch_rows, allow_empty=True)


if __name__ == "__main__":
    collect()
