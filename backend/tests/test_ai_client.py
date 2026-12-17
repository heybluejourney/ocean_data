# =============================================================================
# tests/test_ai_client.py : Gemini 호출과 토큰·호출 한도 (common/ai_client.py) - 가짜 Gemini 사용
# -----------------------------------------------------------------------------
# - 진짜 Gemini 를 부르지 않습니다. conftest.py 의 fake_gemini 가 urlopen 자리에서 대신 답합니다.
#   → 토큰을 쓰지 않고, 429·503·시간 초과 같은 "일부러 만들기 어려운 실패"도 마음대로 시험할 수 있음
# - pytest.raises(예외, match="글자") : with 블록 안에서 그 예외가 나야 통과.
#   match 는 오류 메시지에 그 글자(정규식)가 들어 있는지까지 확인
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import date, timedelta

# --- 외부 라이브러리 ---
import pytest

# --- 우리 프로젝트 모듈 ---
from app.common import ai_client
from app.common.ai_client import AIError, AINotSent, generate, usage_today
from app.core.config import settings


# -----------------------------------------------------------------------------
# 보내는 요청의 모양
# -----------------------------------------------------------------------------
def test_request_shape(fake_gemini):
    assert generate("대본") == fake_gemini.default_text
    sent = fake_gemini.requests[0]
    assert sent["body"]["contents"][0]["parts"][0]["text"] == "대본"
    assert sent["body"]["generationConfig"]["maxOutputTokens"] == 300
    assert ai_client.DEFAULT_MODEL in sent["url"]          # GEMINI_MODEL 이 비면 기본 모델
    assert sent["headers"]["x-goog-api-key"] == settings.gemini_api_key
    assert settings.gemini_api_key not in sent["url"]              # 키는 주소가 아니라 헤더로 (로그에 안 남게)
    assert sent["timeout"] == settings.ai_timeout


def test_max_output_tokens_from_settings(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "ai_max_output_tokens", 120)
    generate("대본")
    assert fake_gemini.requests[0]["body"]["generationConfig"]["maxOutputTokens"] == 120


def test_model_from_settings(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "gemini_model", "my-test-model")
    generate("대본")
    assert "/models/my-test-model:generateContent" in fake_gemini.requests[0]["url"]


# -----------------------------------------------------------------------------
# 사용량 장부
# -----------------------------------------------------------------------------
def test_usage_is_recorded(fake_gemini):
    fake_gemini.reply("좋음", prompt_tokens=150, total_tokens=200)
    fake_gemini.reply("좋음", prompt_tokens=100, total_tokens=180)
    generate("a")
    generate("b")
    usage = usage_today()
    assert usage["calls"] == 2
    assert usage["prompt_tokens"] == 250
    assert usage["output_tokens"] == 50 + 80   # total - prompt
    assert usage["total_tokens"] == 380
    assert usage["blocked"] == 0
    assert usage["date"] == date.today().isoformat()


def test_usage_without_metadata(fake_gemini):
    """usageMetadata 가 빠진 응답이 와도 오류 없이 0 으로 셉니다."""
    fake_gemini.raw({"candidates": [{"content": {"parts": [{"text": "좋음"}]}}]})
    assert generate("a") == "좋음"
    assert usage_today()["total_tokens"] == 0
    assert usage_today()["calls"] == 1


def test_usage_resets_on_new_day(fake_gemini):
    generate("a")
    ai_client._usage["date"] = date.today() - timedelta(days=1)  # 장부가 어제 것인 척
    usage = usage_today()
    assert usage["calls"] == 0 and usage["total_tokens"] == 0


# -----------------------------------------------------------------------------
# 하루 한도
# -----------------------------------------------------------------------------
def test_daily_call_limit(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_call_limit", 2)
    generate("a")
    generate("b")
    with pytest.raises(AINotSent, match="호출 한도 소진"):
        generate("c")
    assert fake_gemini.count == 2            # 세 번째는 Gemini 에 보내지도 않음
    assert usage_today()["blocked"] == 1


def test_daily_token_limit(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_token_limit", 300)
    generate("a")  # 200 토큰
    generate("b")  # 400 토큰 → 보낼 때는 200 < 300 이라 통과 (보내기 전 검사라 한 번은 넘을 수 있음)
    with pytest.raises(AINotSent, match="토큰 한도 소진"):
        generate("c")
    assert fake_gemini.count == 2


def test_zero_means_no_limit(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_call_limit", 0)
    monkeypatch.setattr(settings, "ai_daily_token_limit", 0)
    for _ in range(60):  # 기본 한도 50 보다 많이
        generate("a")
    assert fake_gemini.count == 60
    assert usage_today()["limits"]["daily_calls"] is None


def test_limit_is_reset_next_day(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_call_limit", 1)
    generate("a")
    with pytest.raises(AINotSent):
        generate("b")
    ai_client._usage["date"] = date.today() - timedelta(days=1)
    generate("c")  # 날짜가 바뀌면 다시 됨
    assert fake_gemini.count == 2


def test_no_key(fake_gemini, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(AINotSent, match="GEMINI_API_KEY"):
        generate("a")
    assert fake_gemini.count == 0
    assert usage_today()["calls"] == 0


def test_not_sent_is_also_ai_error():
    """AINotSent 는 AIError 의 자식 → `except AIError` 로도 잡혀야 기존 코드가 그대로 동작."""
    assert issubclass(AINotSent, AIError)


# -----------------------------------------------------------------------------
# 실패를 AIError 로 바꾸기
# -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "code, words",
    [(400, "요청 형식"), (403, "권한"), (404, "없는 모델"), (429, "한도 초과"), (503, "혼잡"), (500, "AI 서버 오류")],
)
def test_http_errors(fake_gemini, code, words):
    fake_gemini.fail_http(code)
    with pytest.raises(AIError, match=f"HTTP {code}.*{words}") as caught:
        generate("a")
    assert not isinstance(caught.value, AINotSent)  # 요청은 나갔으므로 "안 보냄"이 아님
    assert usage_today()["calls"] == 1              # 실패한 호출도 셈


def test_timeout(fake_gemini):
    fake_gemini.timeout()
    with pytest.raises(AIError, match="응답이 없음"):
        generate("a")


def test_answer_cut_by_max_tokens(fake_gemini):
    """maxOutputTokens 에 닿아 잘린 답은 화면에 쓰지 않음. 하지만 쓴 토큰은 장부에 남아야 함."""
    fake_gemini.reply("애월 바다는 지금 좋음 등급이고 파고가", finish="MAX_TOKENS", total_tokens=450)
    with pytest.raises(AIError, match="잘림"):
        generate("a")
    assert usage_today()["total_tokens"] == 450


@pytest.mark.parametrize(
    "body",
    [
        {"candidates": []},                                           # 후보가 비어 있음
        {"promptFeedback": {"blockReason": "SAFETY"}},                # 안전 필터로 막힘
        {"candidates": [{"content": {"parts": [{"text": "   "}]}}]},  # 공백뿐
    ],
)
def test_empty_answers(fake_gemini, body):
    fake_gemini.raw(body)
    with pytest.raises(AIError):
        generate("a")


def test_error_message_has_no_key(fake_gemini):
    """오류 메시지는 /api/health 에 나가므로 키가 들어 있으면 안 됩니다."""
    fake_gemini.fail_http(400)
    with pytest.raises(AIError) as caught:
        generate("a")
    assert settings.gemini_api_key not in str(caught.value)
