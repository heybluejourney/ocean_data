# =============================================================================
# collectors/lunar_calendar.py : 천문연구원 음양력 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15012679 한국천문연구원_음양력 정보 (getLunCalInfo)
#     요청 주소: https://apis.data.go.kr/B090041/openapi/service/LrsrCldInfoService/getLunCalInfo
#     파라미터 : solYear(양력 연), solMonth(양력 월 2자리), solDay(생략하면 한 달 전체), _type=json
# - 흐름: 이번 달 + 다음 달 = 2번 호출 (각 28~31건) → 손질 → lunar_calendar 교체 → 기록
#   다음 달까지 받는 이유: 말일 밤에도 "내일"의 음력 날짜(물때 계산용)가 있도록.
# - 실행: (backend 폴더에서) python -m collectors.lunar_calendar
# - 수집 주기(예정): 하루 1번
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time
from datetime import date, datetime

# --- 우리 프로젝트 모듈 ---
from app.models import LunarCalendar  # 저장할 테이블 (lunar_calendar)
from collectors.common import CALL_INTERVAL, extract_items, fetch_json, run_collector

API_NAME = "lunar_calendar"
URL = "https://apis.data.go.kr/B090041/openapi/service/LrsrCldInfoService/getLunCalInfo"


def _int_or_none(value) -> int | None:
    """숫자 문자열이면 int, 비어 있으면 None."""
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 lunar_calendar 의 열 이름과 자료형에 맞게 손질합니다."""
    return {
        # solDay 는 "01" 처럼 문자열, solYear·solMonth 는 숫자로 옴 → int() 로 맞춤
        "sol_date": date(int(item["solYear"]), int(item["solMonth"]), int(item["solDay"])),
        "sol_week": (str(item.get("solWeek") or "").strip() or None),
        "lun_year": int(item["lunYear"]),
        "lun_month": int(item["lunMonth"]),
        "lun_day": int(item["lunDay"]),
        # lunLeapmonth : "윤" = 윤달, "평" = 평달
        "is_leap_month": str(item.get("lunLeapmonth") or "").strip() == "윤",
        "lun_month_days": _int_or_none(item.get("lunNday")),
        "lun_secha": (str(item.get("lunSecha") or "").strip() or None),
        "lun_wolgeon": (str(item.get("lunWolgeon") or "").strip() or None),
        "lun_iljin": (str(item.get("lunIljin") or "").strip() or None),
        "sol_jd": _int_or_none(item.get("solJd")),
        "collected_at": collected_at,
    }


def _next_month(year: int, month: int) -> tuple[int, int]:
    """다음 달의 (연, 월). 12월이면 다음 해 1월."""
    return (year + 1, 1) if month == 12 else (year, month + 1)


def fetch_rows(collected_at: datetime) -> list[dict]:
    """이번 달과 다음 달의 음양력을 받아 손질한 행 목록을 돌려줍니다."""
    this_month = (collected_at.year, collected_at.month)
    months = [this_month, _next_month(*this_month)]  # *튜플 : (2026, 12) 를 두 인자로 풀어서 넘김
    rows = []
    for i, (year, month) in enumerate(months):
        if i:
            time.sleep(CALL_INTERVAL)
        data = fetch_json(URL, {
            "_type": "json", "numOfRows": "50", "pageNo": "1",
            "solYear": str(year), "solMonth": f"{month:02d}",  # :02d → 1 을 "01" 처럼 두 자리로
        })
        items = extract_items(data)
        print(f"  {year}-{month:02d}: {len(items)}건")
        rows.extend(clean(item, collected_at) for item in items)
    return rows


def collect() -> int:
    """이번 달·다음 달 음양력을 수집해 lunar_calendar 를 교체합니다."""
    return run_collector(API_NAME, LunarCalendar, fetch_rows)


if __name__ == "__main__":
    collect()
