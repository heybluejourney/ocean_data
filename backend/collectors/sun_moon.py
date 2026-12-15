# =============================================================================
# collectors/sun_moon.py : 천문연구원 해·달 출몰 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15012688 한국천문연구원_출몰시각 정보 (getAreaRiseSetInfo)
#     요청 주소: https://apis.data.go.kr/B090041/openapi/service/RiseSetInfoService/getAreaRiseSetInfo
#     파라미터 : location(지역 이름), locdate(날짜 yyyyMMdd), _type=json
#     ※ 천문연구원 API는 dataType 이 아니라 _type=json 을 넣어야 JSON 으로 옵니다.
# - 흐름: 제주·서귀포 2곳 × 오늘 = 2번 호출 → 손질 → sun_moon 교체 → 기록
# - 실행: (backend 폴더에서) python -m collectors.sun_moon
# - 수집 주기(예정): 하루 1번 (날짜가 바뀌면 다시)
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import time
from datetime import datetime
from datetime import time as dtime  # 시각 자료형. 위의 time 모듈(sleep)과 이름이 겹쳐서 dtime 으로 부름

# --- 우리 프로젝트 모듈 ---
from app.models import SunMoon  # 저장할 테이블 (sun_moon)
from collectors.common import CALL_INTERVAL, extract_items, fetch_json, run_collector, to_decimal
from collectors.jeju_points import RISE_SET_LOCATIONS  # ["제주", "서귀포"]

API_NAME = "sun_moon"
URL = "https://apis.data.go.kr/B090041/openapi/service/RiseSetInfoService/getAreaRiseSetInfo"

# API 항목 이름 → 테이블 열 이름
TIME_FIELDS = {
    "sunrise": "sunrise", "suntransit": "sun_transit", "sunset": "sunset",
    "moonrise": "moonrise", "moontransit": "moon_transit", "moonset": "moonset",
    "civilm": "civil_dawn", "civile": "civil_dusk",
    "nautm": "nautical_dawn", "naute": "nautical_dusk",
    "astm": "astro_dawn", "aste": "astro_dusk",
}


def parse_hhmm(value) -> dtime | None:
    """"0730  " → 07:30, 122850 → 12:28:50. 비어 있거나 "----" 같은 값이면 None.

    - 대부분 "HHmm" 뒤에 공백이 붙어 오고, suntransit 만 HHmmss 숫자로 옵니다.
    - isdigit() : 문자열이 모두 숫자인지 확인 ("----" 는 False)
    """
    text = str(value or "").strip()
    if not text.isdigit():
        return None
    if len(text) == 4:      # HHmm
        return dtime(int(text[:2]), int(text[2:]))
    if len(text) == 6:      # HHmmss
        return dtime(int(text[:2]), int(text[2:4]), int(text[4:]))
    return None


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 sun_moon 의 열 이름과 자료형에 맞게 손질합니다."""
    row = {
        "location": str(item["location"]).strip(),
        # locdate 는 20261215 숫자로 옴 → strptime 으로 날짜로 바꾼 뒤 .date()
        "loc_date": datetime.strptime(str(item["locdate"]), "%Y%m%d").date(),
        "latitude": to_decimal(item.get("latitudeNum")),
        "longitude": to_decimal(item.get("longitudeNum")),
        "collected_at": collected_at,
    }
    for api_key, column in TIME_FIELDS.items():
        row[column] = parse_hhmm(item.get(api_key))
    return row


def fetch_rows(collected_at: datetime) -> list[dict]:
    """제주·서귀포의 오늘 해·달 출몰 시각을 받아 손질한 행 목록을 돌려줍니다."""
    rows = []
    for i, location in enumerate(RISE_SET_LOCATIONS):
        if i:
            time.sleep(CALL_INTERVAL)
        data = fetch_json(URL, {
            "_type": "json", "location": location, "locdate": collected_at.strftime("%Y%m%d"),
        })
        items = extract_items(data)
        print(f"  {location} {collected_at:%m-%d}: {len(items)}건")
        rows.extend(clean(item, collected_at) for item in items)
    return rows


def collect() -> int:
    """오늘 해·달 출몰 시각을 수집해 sun_moon 을 교체합니다."""
    return run_collector(API_NAME, SunMoon, fetch_rows)


if __name__ == "__main__":
    collect()
