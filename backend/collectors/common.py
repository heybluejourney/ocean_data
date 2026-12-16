# =============================================================================
# collectors/common.py : 모든 수집기가 함께 쓰는 도구
# -----------------------------------------------------------------------------
# - 식당으로 치면 "입고 담당의 공통 업무 규칙"입니다. (note/4-0.DB_collect.md 3장)
#     · 시장에 다녀오기          → fetch_json()     : 공공 API 호출, 429·서버 오류면 잠시 쉬고 재시도
#     · 바구니에서 재료 꺼내기   → extract_items()   : 응답 JSON에서 item 목록만 꺼내기
#     · 큰 재료 여러 번 나르기   → fetch_all_pages() : 300건씩 나뉜 응답을 끝까지 받기 (ROMS 등)
#     · 재료 손질               → to_decimal(), to_float(), parse_kst(), parse_compact_kst() : 문자열 → 숫자·시각
#     · 기상청 발표 시각 고르기   → recent_base_times() : 지금 받을 수 있는 최근 발표 시각 목록
#     · 새 재료 들어온 뒤 교체   → run_collector()   : 성공했을 때만 한 트랜잭션으로 지우고 넣기
#     · 입고 일지 쓰기           → run_collector()   : collect_log 에 성공·실패 기록
# - 각 API 수집기(cctv.py 등)는 "어떻게 받아서 어떻게 손질하는지"만 쓰고,
#   나머지(재시도, 교체 저장, 기록)는 이 파일의 함수를 그대로 씁니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : delete()·insert(), 세션(트랜잭션)으로 DB에 저장
#   ※ 공공 API 호출은 기본 내장 모듈 urllib 로 합니다. (설치 필요 없음)
# =============================================================================

# --- 기본 내장 모듈 ---
import json  # 응답 문자열(JSON)을 파이썬 dict/list 로 바꾸기
import math  # math.ceil : 올림 (전체 건수 ÷ 한 페이지 건수 → 페이지 수)
import time  # time.sleep(초) : 재시도 전에 잠시 쉬기
import urllib.error  # HTTPError(4xx·5xx 응답), URLError(접속 실패) 같은 예외
import urllib.parse  # 파라미터 dict 를 "a=1&b=2" 형태로 바꾸기 (+ 한글·특수문자 인코딩)
import urllib.request  # 인터넷 주소로 요청 보내기
from collections.abc import Callable  # "함수"를 인자로 받을 때 자료형 표시
from datetime import datetime, timedelta  # 수집 시각, 시간 더하기·빼기(timedelta)
from decimal import Decimal, InvalidOperation  # 좌표를 오차 없는 소수로, 변환 실패 예외
from zoneinfo import ZoneInfo  # 시간대. "Asia/Seoul" = 한국 시간(+09:00)

# --- 외부 라이브러리 ---
from sqlalchemy import delete, insert

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings  # .env 의 API 키
from app.core.database import Base, SessionLocal  # 모델 부모 클래스, 세션 공장
from app.models import CollectLog  # 수집 기록 테이블

# 한국 시간대. 수집 시각을 "2026-12-11 17:40+09:00" 처럼 시간대까지 붙여 저장합니다.
KST = ZoneInfo("Asia/Seoul")

# 재시도 설정
#   MAX_TRIES   : 최대 시도 횟수 (처음 1번 + 재시도 2번)
#   RETRY_WAIT  : 재시도 전 기다리는 시간(초). 시도할 때마다 2배로 늘림 (5초 → 10초)
#                 → "지수 백오프": 서버가 바쁠 때 점점 더 오래 기다려서 부담을 줄이는 방법
#   RETRY_CODES : 재시도할 HTTP 상태 코드
#                 429 = 호출이 너무 많음(한도 초과), 500·502·503·504 = 서버 쪽 일시 오류
#                 ※ 400(요청 잘못), 401·403(키 문제)은 다시 해도 똑같이 실패하므로 재시도 안 함
MAX_TRIES = 3
RETRY_WAIT = 5
RETRY_CODES = {429, 500, 502, 503, 504}
TIMEOUT = 30  # 응답을 기다리는 최대 시간(초). 넘으면 실패로 처리 (무한정 멈춰 있지 않게)

# 연달아 호출할 때 사이사이 쉬는 시간(초)
#   공공데이터포털은 "초당 호출 수"도 제한합니다. 2026-12-11에 10개를 동시에 호출했다가 429가 났습니다.
#   그래서 여러 번 부를 때는 항상 하나씩, 조금씩 쉬면서 부릅니다.
CALL_INTERVAL = 0.3


class CollectError(Exception):
    """수집 실패를 나타내는 예외. 메시지는 collect_log.last_error 에 그대로 저장됩니다."""


def now_kst() -> datetime:
    """지금 시각을 한국 시간(시간대 포함)으로 돌려줍니다."""
    return datetime.now(KST)


def _mask(text: str) -> str:
    """오류 메시지에 API 키가 섞여 있으면 *** 로 가립니다. (로그·DB에 키가 남지 않게)"""
    for secret in (settings.data_go_kr_api_key, settings.kma_apihub_key):
        if secret:
            text = text.replace(secret, "***")
            # URL 에 들어갈 때 인코딩된 모양(예: + → %2B)으로도 가림
            text = text.replace(urllib.parse.quote(secret, safe=""), "***")
    return text


def fetch_json(url: str, params: dict, key_param: str = "serviceKey") -> dict:
    """공공 API를 호출해서 JSON(dict)을 돌려줍니다. 일시 오류면 잠시 쉬고 재시도합니다.

    - url       : 요청 주소 (? 앞부분)
    - params    : 요청 파라미터 (키는 넣지 않아도 됨. 여기서 자동으로 붙임)
    - key_param : 키 파라미터 이름. 공공데이터포털은 "serviceKey", 기상청 API허브는 "authKey"
    - 실패하면 CollectError 를 일으킵니다.
    """
    key = settings.data_go_kr_api_key if key_param == "serviceKey" else settings.kma_apihub_key
    if not key:
        raise CollectError(f".env 에 {key_param} 로 쓸 API 키가 없습니다.")

    # urlencode : {"pageNo": "1"} → "pageNo=1". 키에 + / = 같은 문자가 있어도 안전하게 바꿔 줌
    #   (그래서 .env 에는 Decoding 키를 넣어 두고, 인코딩은 여기서 한 번만 합니다)
    full_url = url + "?" + urllib.parse.urlencode({**params, key_param: key})

    wait = RETRY_WAIT
    for attempt in range(1, MAX_TRIES + 1):
        try:
            with urllib.request.urlopen(full_url, timeout=TIMEOUT) as resp:
                body = resp.read().decode("utf-8")
            break  # 성공하면 반복문을 빠져나감
        except urllib.error.HTTPError as e:
            # HTTPError : 서버가 응답은 했지만 상태 코드가 4xx·5xx 인 경우
            if e.code in RETRY_CODES and attempt < MAX_TRIES:
                print(f"  HTTP {e.code} → {wait}초 쉬고 다시 시도 ({attempt}/{MAX_TRIES})")
                time.sleep(wait)
                wait *= 2
                continue
            detail = e.read().decode("utf-8", "replace")[:200]
            raise CollectError(_mask(f"HTTP {e.code}: {detail}")) from None
        except (urllib.error.URLError, TimeoutError) as e:
            # URLError : 인터넷 끊김, 주소 오류 등으로 아예 응답을 못 받은 경우
            if attempt < MAX_TRIES:
                print(f"  접속 실패({type(e).__name__}) → {wait}초 쉬고 다시 시도 ({attempt}/{MAX_TRIES})")
                time.sleep(wait)
                wait *= 2
                continue
            raise CollectError(_mask(f"접속 실패: {e}")) from None

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        # 키 오류 등은 JSON 대신 XML 로 오는 경우가 있음 → 앞부분만 메시지로 남김
        raise CollectError(_mask(f"JSON 이 아닌 응답: {body[:200]}")) from None

    # 공공 API는 HTTP 200 이어도 본문의 resultCode 로 오류를 알려 줍니다.
    #   "00" = 정상, "03" = 데이터 없음(NO_DATA), 그 밖 = 오류
    #   응답 구조가 API 마다 달라서 (response > header 또는 바로 header) 둘 다 확인합니다.
    header = data.get("response", data).get("header", {})
    code = str(header.get("resultCode", "00"))
    if code not in ("00", "0", "03"):
        raise CollectError(f"resultCode={code} {header.get('resultMsg', '')}")
    return data


def extract_items(data: dict) -> list[dict]:
    """응답 JSON 어디에 있든 "item" 을 찾아 항상 list 로 돌려줍니다.

    - API 마다 구조가 달라서(response > body > items > item / body > items > item)
      dict 를 안쪽으로 따라 들어가며 "item" 키를 찾습니다. (재귀 함수: 자기 자신을 다시 부름)
    - item 이 1건이면 list 가 아니라 dict 로 오는 API가 있어서 [dict] 로 감쌉니다.
    - 데이터가 없으면 빈 list 를 돌려줍니다.
    """
    if isinstance(data, dict):
        if "item" in data:
            item = data["item"]
            if isinstance(item, list):
                return item
            return [item] if item else []
        for value in data.values():
            found = extract_items(value)
            if found:
                return found
    return []


def fetch_all_pages(url: str, params: dict, page_size: int = 300) -> list[dict]:
    """여러 페이지에 나뉜 응답을 끝까지 받아 item 을 모두 모아 돌려줍니다.

    - 해양조사원 API는 한 번에 최대 300건(numOfRows 최대값)만 줍니다.
      그래서 첫 페이지의 totalCount(전체 건수)를 보고 필요한 만큼 pageNo 를 늘려 가며 부릅니다.
      예: 전체 50,374건 → 50,374 ÷ 300 = 167.9 → 올림해서 168페이지 = 168번 호출
    - 페이지 사이에는 CALL_INTERVAL 만큼 쉽니다. (초당 호출 제한 대비)
    """
    first = fetch_json(url, {**params, "pageNo": "1", "numOfRows": str(page_size)})
    items = extract_items(first)
    body = first.get("response", first).get("body", {}) or {}
    total = int(body.get("totalCount") or len(items))
    pages = math.ceil(total / page_size) if total else 1
    for page in range(2, pages + 1):
        time.sleep(CALL_INTERVAL)
        if page % 20 == 0:  # 오래 걸리는 수집은 진행 상황을 가끔 보여 줌
            print(f"  {page}/{pages} 페이지")
        data = fetch_json(url, {**params, "pageNo": str(page), "numOfRows": str(page_size)})
        items.extend(extract_items(data))
    if total and len(items) != total:
        # 받는 도중 원본 데이터가 바뀌면 건수가 어긋날 수 있음 → 섞인 데이터를 저장하지 않게 실패 처리
        raise CollectError(f"건수 불일치: totalCount={total}, 받은 건수={len(items)}")
    return items


# -----------------------------------------------------------------------------
# 손질(정제) 도구: API 값은 대부분 문자열이거나 비어 있을 수 있어서 안전하게 바꿉니다.
# -----------------------------------------------------------------------------
def to_decimal(value) -> Decimal | None:
    """"33.517967" 같은 값을 Decimal(정확한 소수)로. 비어 있거나 숫자가 아니면 None. (좌표용)"""
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return None


def to_float(value) -> float | None:
    """"18.6", 18.6 같은 값을 float 로. 비어 있거나 숫자가 아니면 None. (수온·풍속 같은 측정값용)"""
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


def parse_kst(value: str) -> datetime:
    """"2026-12-11 17:00" 또는 "2026-12-11 17:00:00" 을 한국 시간대가 붙은 datetime 으로 바꿉니다.

    - strptime(문자열, 형식) : 정해진 형식의 문자열을 datetime 으로 읽음 (%H 시, %M 분, %S 초)
    - .replace(tzinfo=KST)   : API 시각은 한국 시간이므로 시간대 정보를 붙임
    """
    text = str(value).strip()
    fmt = "%Y-%m-%d %H:%M:%S" if text.count(":") == 2 else "%Y-%m-%d %H:%M"
    return datetime.strptime(text, fmt).replace(tzinfo=KST)


def parse_compact_kst(value) -> datetime:
    """기상청식 붙여 쓴 시각 "202612151030"(yyyyMMddHHmm)을 한국 시간 datetime 으로 바꿉니다.

    - 기상청 API는 시각을 숫자(202612151030)로 주기도, 문자열로 주기도 해서 str() 로 맞춥니다.
    - 단기예보는 날짜와 시각이 따로 와서("20261215" + "1200") 이어 붙여 넘기면 됩니다.
    """
    return datetime.strptime(str(value).strip(), "%Y%m%d%H%M").replace(tzinfo=KST)


# -----------------------------------------------------------------------------
# 기상청 발표 시각 도구
#   기상청 예보는 정해진 시각에만 발표됩니다. "지금 받을 수 있는 가장 최근 발표"를 골라야
#   요청이 성공합니다. 아직 올라오지 않은 발표를 요청하면 NO_DATA(03)가 옵니다.
# -----------------------------------------------------------------------------
# 단기예보 발표 시각: 하루 8번 (02·05·08·11·14·17·20·23시). 발표 후 약 10분 뒤부터 조회됩니다.
SHORT_BASE_HOURS = [2, 5, 8, 11, 14, 17, 20, 23]
# 중기예보 발표 시각: 하루 2번 (06·18시)
MID_BASE_HOURS = [6, 18]


def recent_base_times(now: datetime, base_hours: list[int], delay_minutes: int, count: int) -> list[datetime]:
    """지금 기준으로 이미 발표된 최근 발표 시각을 새것부터 count 개 돌려줍니다.

    - delay_minutes : 발표 후 실제로 조회되기까지 기다릴 시간(분)
    - 예: 지금 12:40, 단기예보(delay 15) → [11:00, 08:00, 05:00]
    - 최신 발표가 아직 안 올라왔을 수 있어서, 수집기는 이 목록을 앞에서부터 차례로 시도합니다.
    """
    t = now - timedelta(minutes=delay_minutes)
    result = []
    day = t.replace(hour=0, minute=0, second=0, microsecond=0)
    while len(result) < count:
        # reversed : 큰 시각부터 (23시 → 2시) 거꾸로 훑음
        for hour in reversed(base_hours):
            candidate = day.replace(hour=hour)
            if candidate <= t:
                result.append(candidate)
                if len(result) == count:
                    break
        day -= timedelta(days=1)  # 하루 전으로 넘어가서 계속 찾기
    return result


def fetch_latest_mid(url: str, reg_id: str, now: datetime) -> tuple[datetime, dict]:
    """중기예보(해상·기온)에서 받을 수 있는 가장 최근 발표 1건을 찾아 (발표 시각, item) 으로 돌려줍니다.

    - 중기예보는 06시·18시에 발표되지만, 2026-12-11·15 모두 13시 무렵에 "오늘 06시"가 NO_DATA 였습니다.
      그래서 최근 발표부터 차례로 시도하고, NO_DATA 면 그 이전 발표로 거슬러 올라갑니다. (최대 4개 = 이틀)
    - 모두 실패하면 CollectError
    """
    for candidate in recent_base_times(now, MID_BASE_HOURS, delay_minutes=30, count=4):
        data = fetch_json(url, {
            "dataType": "JSON", "pageNo": "1", "numOfRows": "10",
            "regId": reg_id, "tmFc": candidate.strftime("%Y%m%d%H%M"),  # 예: 202612141800
        })
        items = extract_items(data)
        print(f"  {reg_id} 발표 {candidate:%m-%d %H:%M}: {len(items)}건")
        if items:
            return candidate, items[0]
        time.sleep(CALL_INTERVAL)
    raise CollectError(f"{reg_id}: 최근 발표 4개 모두 NO_DATA 입니다.")


def _write_log(api_name: str, attempted_at: datetime, ok: bool,
               row_count: int | None = None, error: str | None = None, session=None) -> None:
    """collect_log 에 이 API의 마지막 결과를 덮어씁니다.

    - session 을 받으면 그 세션(트랜잭션) 안에서 쓰고, 없으면 새 세션을 열어 바로 commit 합니다.
    - session.get(모델, 기본키) : 기본키로 1행을 찾음. 없으면 None
    """
    def write(s):
        log = s.get(CollectLog, api_name)
        if log is None:  # 처음 수집하는 API면 새 행을 만듦
            log = CollectLog(api_name=api_name)
            s.add(log)
        log.last_attempt_at = attempted_at
        log.last_status = "success" if ok else "fail"
        if ok:
            log.last_success_at = attempted_at
            log.last_row_count = row_count
            log.last_error = None
        else:
            # 실패하면 last_success_at, last_row_count 는 그대로 둡니다.
            # → 대시보드는 "마지막으로 성공한 데이터"와 그 시각을 계속 보여 줄 수 있음
            log.last_error = (error or "")[:2000]

    if session is not None:
        write(session)
    else:
        with SessionLocal() as s, s.begin():  # s.begin() : with 블록이 끝나면 자동 commit
            write(s)


def run_collector(api_name: str, model: type[Base],
                  fetch_rows: Callable[[datetime], list[dict]], allow_empty: bool = False) -> int:
    """수집기 공통 흐름: 받아 오기 → (성공하면) 교체 저장 + 기록 / (실패하면) 기록만.

    - api_name    : collect_log 에 남길 이름 (보통 테이블 이름과 같게)
    - model       : 저장할 모델 클래스 (예: JejuCctv)
    - fetch_rows  : API를 불러 손질까지 끝낸 행 목록(dict 의 list)을 돌려주는 함수.
                    수집 시각을 인자로 받아 각 행의 collected_at 에 넣습니다.
    - allow_empty : 0건도 "정상"인 API면 True. (태풍정보·기상특보: 태풍·특보가 없으면 0건이 정상)
                    True 면 0건일 때 테이블을 비우고 성공으로 기록합니다.
                    ※ API 오류는 fetch_json 에서 이미 예외가 나므로, 여기까지 온 0건은 "정말 없음"입니다.
    - 돌려주는 값 : 저장한 행 수 (실패하면 0)

    순서가 중요합니다.
      1) DB를 건드리기 전에 API 호출과 손질을 모두 끝냅니다.
      2) 성공했을 때만 한 트랜잭션 안에서 "기존 행 전부 지우기 → 새 행 넣기 → 기록"을 합니다.
         중간에 오류가 나면 트랜잭션 전체가 취소(rollback)되어 기존 데이터가 그대로 남습니다.
      3) 실패하면 기존 데이터는 그대로 두고 collect_log 에 실패만 기록합니다.
    """
    attempted_at = now_kst()
    print(f"[{api_name}] 수집 시작 {attempted_at:%Y-%m-%d %H:%M:%S}")
    try:
        rows = fetch_rows(attempted_at)
        if not rows and not allow_empty:
            # 0건을 받아 놓고 기존 데이터를 지워 버리면 화면이 텅 비므로, 실패로 처리합니다.
            raise CollectError("받은 데이터가 0건이라 기존 데이터를 유지합니다.")

        with SessionLocal() as session, session.begin():
            # delete(모델) : DELETE FROM 테이블. 최신 데이터만 두는 테이블이라 통째로 교체
            session.execute(delete(model))
            # insert(모델) + dict 목록 : 여러 행을 한꺼번에 INSERT (executemany)
            #   ROMS 처럼 5만 행이 넘을 때도 빠르게 넣을 수 있습니다.
            #   dict 의 키는 모델의 열 이름과 같아야 합니다.
            if rows:  # 빈 목록으로 insert 하면 오류가 나므로 1건 이상일 때만
                session.execute(insert(model), rows)
            _write_log(api_name, attempted_at, ok=True, row_count=len(rows), session=session)
        # with 블록이 오류 없이 끝나면 여기서 commit 이 끝난 상태

        print(f"[{api_name}] 성공: {len(rows)}행 교체 저장")
        return len(rows)

    except Exception as e:  # noqa: BLE001  ← 어떤 오류든 기록을 남기려고 넓게 잡음
        message = _mask(f"{type(e).__name__}: {e}") if not isinstance(e, CollectError) else str(e)
        _write_log(api_name, attempted_at, ok=False, error=message)
        print(f"[{api_name}] 실패: {message} (기존 데이터 유지)")
        return 0
