# =============================================================================
# tests/test_collector_tools.py : 수집기 공통 도구 (collectors/common.py, startup.py) - DB·인터넷 필요 없음
# -----------------------------------------------------------------------------
# - 손질 도구    : to_float, to_decimal, parse_kst, parse_compact_kst, extract_items
# - 발표 시각    : recent_base_times (지금 받을 수 있는 기상청 발표 시각 고르기)
# - API 호출     : fetch_json (재시도, 오류 처리, API 키 가리기) → 가짜 공공 API 응답 사용
# - 서버 시작 수집: is_fresh (오래된 데이터만 다시 받는지)
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from decimal import Decimal

# --- 외부 라이브러리 ---
import pytest

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings
from collectors import common
from collectors.common import (
    KST, CollectError, extract_items, fetch_json, parse_compact_kst, parse_kst,
    recent_base_times, to_decimal, to_float,
)
from collectors.startup import DAILY, is_fresh

# 가짜 공공데이터 키. "+ / =" 처럼 주소에 넣을 때 모양이 바뀌는 글자를 일부러 넣음
FAKE_KEY = "Abc+def/ghi=="


# -----------------------------------------------------------------------------
# 손질 도구
# -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "value, expected",
    [("18.6", 18.6), (18.6, 18.6), (" 3 ", 3.0), ("", None), ("  ", None), (None, None), ("-", None), ("abc", None)],
)
def test_to_float(value, expected):
    assert to_float(value) == expected


@pytest.mark.parametrize(
    "value, expected",
    [("33.517967", Decimal("33.517967")), (126.5, Decimal("126.5")), ("", None), (None, None), ("x", None)],
)
def test_to_decimal(value, expected):
    assert to_decimal(value) == expected


def test_parse_kst():
    assert parse_kst("2026-12-11 17:00") == datetime(2026, 12, 11, 17, 0, tzinfo=KST)
    assert parse_kst("2026-12-11 17:00:30") == datetime(2026, 12, 11, 17, 0, 30, tzinfo=KST)
    assert parse_compact_kst(202612151030) == datetime(2026, 12, 15, 10, 30, tzinfo=KST)  # 숫자로 와도 됨
    assert parse_compact_kst("20261215" + "1200") == datetime(2026, 12, 15, 12, 0, tzinfo=KST)


@pytest.mark.parametrize(
    "data, expected",
    [
        ({"response": {"body": {"items": {"item": [{"a": 1}, {"a": 2}]}}}}, [{"a": 1}, {"a": 2}]),
        ({"body": {"items": {"item": {"a": 1}}}}, [{"a": 1}]),          # 1건이면 dict 로 옴 → list 로
        ({"response": {"body": {"items": ""}}}, []),                     # 데이터 없음
        ({"response": {"body": {"items": {"item": []}}}}, []),
    ],
)
def test_extract_items(data, expected):
    assert extract_items(data) == expected


# -----------------------------------------------------------------------------
# 기상청 발표 시각
# -----------------------------------------------------------------------------
def test_recent_base_times_short_forecast():
    """docstring 의 예: 지금 12:40, 단기예보(발표 후 15분) → 11:00, 08:00, 05:00"""
    now = datetime(2026, 12, 17, 12, 40, tzinfo=KST)
    result = recent_base_times(now, common.SHORT_BASE_HOURS, delay_minutes=15, count=3)
    assert [t.hour for t in result] == [11, 8, 5]


def test_recent_base_times_waits_for_delay():
    """11:10 이면 11시 발표가 아직 안 올라왔으므로(15분 대기) 08시부터."""
    now = datetime(2026, 12, 17, 11, 10, tzinfo=KST)
    assert recent_base_times(now, common.SHORT_BASE_HOURS, 15, 1)[0].hour == 8


def test_recent_base_times_goes_to_yesterday():
    """새벽 1시면 오늘 발표가 아직 없어서 어제 23시, 20시 …"""
    now = datetime(2026, 12, 17, 1, 0, tzinfo=KST)
    result = recent_base_times(now, common.SHORT_BASE_HOURS, 15, 2)
    assert result == [datetime(2026, 12, 16, 23, 0, tzinfo=KST), datetime(2026, 12, 16, 20, 0, tzinfo=KST)]


def test_recent_base_times_mid_forecast():
    now = datetime(2026, 12, 17, 13, 0, tzinfo=KST)
    result = recent_base_times(now, common.MID_BASE_HOURS, delay_minutes=30, count=4)
    assert [(t.day, t.hour) for t in result] == [(17, 6), (16, 18), (16, 6), (15, 18)]


# -----------------------------------------------------------------------------
# fetch_json : 가짜 공공 API
# -----------------------------------------------------------------------------
class FakePublicApi:
    """urlopen 자리에서 공공 API 인 척 답하는 가짜. 넣어 둔 응답을 순서대로 하나씩 씁니다.

    - ("json", dict)  : 정상 응답 본문
    - ("text", str)   : JSON 이 아닌 본문 (예: XML 오류)
    - ("http", 코드, 본문) : HTTP 오류
    """

    def __init__(self, *responses):
        self.responses = list(responses)
        self.urls = []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        kind, *rest = self.responses.pop(0)  # *rest : 나머지 값을 목록으로 받음
        if kind == "http":
            code, body = rest
            raise urllib.error.HTTPError(url, code, "error", {}, io.BytesIO(body.encode("utf-8")))
        if kind == "urlerror":
            raise urllib.error.URLError("연결 끊김")
        body = json.dumps(rest[0]) if kind == "json" else rest[0]
        return io.BytesIO(body.encode("utf-8"))


OK_BODY = {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": [{"a": 1}]}}}}


@pytest.fixture
def api(monkeypatch):
    """가짜 공공 API 를 끼우는 함수를 돌려줌. 재시도 대기(time.sleep)는 0초로 바꿔 테스트를 빠르게."""
    monkeypatch.setattr(settings, "data_go_kr_api_key", FAKE_KEY)
    monkeypatch.setattr(settings, "kma_apihub_key", "")
    monkeypatch.setattr(common.time, "sleep", lambda seconds: None)

    def install(*responses):
        fake = FakePublicApi(*responses)
        monkeypatch.setattr(urllib.request, "urlopen", fake)
        return fake

    return install


def test_fetch_json_ok(api):
    fake = api(("json", OK_BODY))
    assert fetch_json("https://example.test/api", {"pageNo": "1"}) == OK_BODY
    # 키는 인코딩되어 serviceKey 로 붙음 (+ → %2B, / → %2F, = → %3D)
    assert "serviceKey=Abc%2Bdef%2Fghi%3D%3D" in fake.urls[0]
    assert "pageNo=1" in fake.urls[0]


def test_fetch_json_retries_server_errors(api):
    """500·429 같은 일시 오류는 쉬었다가 다시 시도 → 세 번째에 성공."""
    fake = api(("http", 500, "busy"), ("http", 429, "too many"), ("json", OK_BODY))
    assert fetch_json("https://example.test/api", {}) == OK_BODY
    assert len(fake.urls) == 3


def test_fetch_json_gives_up_after_max_tries(api):
    fake = api(*[("http", 503, "down")] * common.MAX_TRIES)
    with pytest.raises(CollectError, match="HTTP 503"):
        fetch_json("https://example.test/api", {})
    assert len(fake.urls) == common.MAX_TRIES


def test_fetch_json_no_retry_on_key_error(api):
    """401·403(키 문제)는 다시 해도 똑같이 실패하므로 한 번만."""
    fake = api(("http", 401, "unauthorized"))
    with pytest.raises(CollectError, match="HTTP 401"):
        fetch_json("https://example.test/api", {})
    assert len(fake.urls) == 1


def test_fetch_json_retries_connection_error(api):
    fake = api(("urlerror",), ("json", OK_BODY))
    assert fetch_json("https://example.test/api", {}) == OK_BODY
    assert len(fake.urls) == 2


def test_fetch_json_masks_key_in_error(api):
    """오류 본문에 요청 주소(키 포함)가 그대로 찍혀 와도 메시지에는 키가 남지 않아야 합니다.

    이 메시지는 collect_log.last_error 에 저장되므로, 키가 남으면 DB 를 보는 누구나 키를 알게 됨
    """
    encoded = urllib.parse.quote(FAKE_KEY, safe="")
    api(("http", 400, f"bad request: serviceKey={encoded} raw={FAKE_KEY}"))
    with pytest.raises(CollectError) as caught:
        fetch_json("https://example.test/api", {})
    message = str(caught.value)
    assert FAKE_KEY not in message
    assert encoded not in message
    assert "***" in message


def test_fetch_json_not_json(api):
    api(("text", "<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</OpenAPI_ServiceResponse>"))
    with pytest.raises(CollectError, match="JSON 이 아닌 응답"):
        fetch_json("https://example.test/api", {})


@pytest.mark.parametrize("code, ok", [("00", True), ("0", True), ("03", True), ("30", False), ("99", False)])
def test_fetch_json_result_code(api, code, ok):
    """HTTP 200 이어도 본문의 resultCode 가 오류면 실패. 03(데이터 없음)은 정상으로 봄."""
    body = {"response": {"header": {"resultCode": code, "resultMsg": "msg"}}}
    api(("json", body))
    if ok:
        assert fetch_json("https://example.test/api", {}) == body
    else:
        with pytest.raises(CollectError, match=f"resultCode={code}"):
            fetch_json("https://example.test/api", {})


def test_fetch_json_missing_key(api):
    with pytest.raises(CollectError, match="authKey"):
        fetch_json("https://example.test/api", {}, key_param="authKey")  # 기상청 API허브 키는 비워 둠


# -----------------------------------------------------------------------------
# is_fresh : 서버 시작 때 다시 받을지
# -----------------------------------------------------------------------------
def test_is_fresh_never_collected():
    now = datetime(2026, 12, 17, 9, 0, tzinfo=KST)
    assert is_fresh(None, now, DAILY) is False
    assert is_fresh(None, now, timedelta(hours=1)) is False


def test_is_fresh_daily_uses_korean_date():
    """DAILY 는 "한국 날짜가 오늘인가"로 판단. DB 가 UTC 로 돌려줘도 한국 시간으로 바꿔 비교해야 함."""
    from datetime import timezone
    now = datetime(2026, 12, 17, 9, 0, tzinfo=KST)
    # 한국 12-17 00:30 = UTC 12-16 15:30 → UTC 날짜로 비교하면 어제로 잘못 판단함
    last_utc = datetime(2026, 12, 16, 15, 30, tzinfo=timezone.utc)
    assert is_fresh(last_utc, now, DAILY) is True
    assert is_fresh(datetime(2026, 12, 16, 23, 50, tzinfo=KST), now, DAILY) is False


def test_is_fresh_interval():
    now = datetime(2026, 12, 17, 9, 0, tzinfo=KST)
    assert is_fresh(now - timedelta(minutes=59), now, timedelta(hours=1)) is True
    assert is_fresh(now - timedelta(hours=1), now, timedelta(hours=1)) is False
