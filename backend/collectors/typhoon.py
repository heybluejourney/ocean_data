# =============================================================================
# collectors/typhoon.py : 기상청 태풍정보 수집기
# -----------------------------------------------------------------------------
# - 공공데이터포털 15043565 기상청_태풍정보 조회서비스 (getTyphoonInfo)
#     요청 주소: https://apis.data.go.kr/1360000/TyphoonInfoService/getTyphoonInfo
#     파라미터 : fromTmFc·toTmFc(조회 기간 yyyyMMdd), dataType=JSON
# - 흐름: 최근 3일 태풍정보 1번 호출 → 손질 → typhoon_info 교체 → 기록
#   태풍이 없으면 NO_DATA(0건)가 정상이므로 allow_empty=True 로 저장합니다. (테이블이 비워짐)
# - ※ 아직 실제 태풍 응답을 본 적이 없어서, 응답 1건을 raw(JSONB)에 통째로 넣고
#      기상청 문서에 나온 항목 이름(typSeq, tmFc, typName, typLat, typLon, typLoc)만 꺼내 봅니다.
#      항목 이름이 다르면 해당 열은 비고(NULL) raw 에는 그대로 남습니다.
# - 실행: (backend 폴더에서) python -m collectors.typhoon
# - 수집 주기(예정): 1시간마다
#
# [외부 라이브러리] 없음 (common.py 와 우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta

# --- 우리 프로젝트 모듈 ---
from app.models import TyphoonInfo  # 저장할 테이블 (typhoon_info)
from collectors.common import extract_items, fetch_json, parse_compact_kst, run_collector, to_float

API_NAME = "typhoon_info"
URL = "https://apis.data.go.kr/1360000/TyphoonInfoService/getTyphoonInfo"

LOOKBACK_DAYS = 2  # 오늘 포함 3일


def _to_int(value) -> int | None:
    """숫자로 바꿀 수 있으면 int, 아니면 None. (항목이 없거나 형식이 다를 때 대비)"""
    number = to_float(value)
    return int(number) if number is not None else None


def _to_time(value) -> datetime | None:
    """yyyyMMddHHmm 이면 시각으로, 형식이 다르면 None. (응답 형식을 아직 확인하지 못해서 안전하게)"""
    try:
        return parse_compact_kst(value) if value else None
    except ValueError:
        return None


def clean(item: dict, collected_at: datetime) -> dict:
    """API 응답 1건을 typhoon_info 행으로 손질합니다. 원본은 raw 에 그대로 둡니다."""
    return {
        "typ_seq": _to_int(item.get("typSeq")),
        "issued_at": _to_time(item.get("tmFc")),
        "typ_name": (str(item.get("typName") or "").strip() or None),
        "latitude": to_float(item.get("typLat")),
        "longitude": to_float(item.get("typLon")),
        "location": (str(item.get("typLoc") or "").strip() or None),
        "raw": item,  # dict 를 그대로 넣으면 SQLAlchemy 가 JSONB 로 바꿔 저장
        "collected_at": collected_at,
    }


def fetch_rows(collected_at: datetime) -> list[dict]:
    """최근 3일 태풍정보를 받아 손질한 행 목록을 돌려줍니다. 태풍이 없으면 빈 목록."""
    data = fetch_json(URL, {
        "dataType": "JSON", "pageNo": "1", "numOfRows": "300",
        "fromTmFc": (collected_at - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d"),
        "toTmFc": collected_at.strftime("%Y%m%d"),
    })
    items = extract_items(data)
    print(f"  최근 {LOOKBACK_DAYS + 1}일 태풍정보: {len(items)}건")
    return [clean(item, collected_at) for item in items]


def collect() -> int:
    """태풍정보를 수집해 typhoon_info 를 교체합니다. (태풍이 없어 0건이어도 성공)"""
    return run_collector(API_NAME, TyphoonInfo, fetch_rows, allow_empty=True)


if __name__ == "__main__":
    collect()
