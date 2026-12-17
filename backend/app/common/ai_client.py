# =============================================================================
# common/ai_client.py : 외부 전문가(AI)에게 전화 걸기 - Google Gemini API 호출
# -----------------------------------------------------------------------------
# - 식당으로 치면 "전문가에게 거는 전화기"입니다. 무엇을 물을지(대본)는 prompt.py 가 쓰고,
#   이 파일은 그 대본을 Gemini 에 보내고 답 문장을 받아 오는 일만 합니다.
# - 강의 자료의 과정 AI 서버(강의실 내부망 전용) 대신 Google AI Studio 무료 등급을 씁니다. (12-16)
#     주소: POST https://generativelanguage.googleapis.com/v1beta/models/{모델}:generateContent
#     키  : 헤더 x-goog-api-key 에 담아 보냄
#           (주소 ?key=... 에 넣으면 오류 메시지나 로그에 키가 찍힐 수 있어서 헤더로 보냄)
# - 실패는 모두 AIError 하나로 바꿔서 올려 보냅니다.
#   그중 "보내기도 전에 멈춘 실패"(키 없음, 우리 하루 한도 소진)는 자식 예외 AINotSent 로 올립니다.
#   키 없음, 시간 초과, 한도 초과(429), 서버 혼잡(503), 빈 응답, 우리 하루 한도 소진 …
#   → 부르는 쪽(services/briefing.py)은 "실패하면 기본 문장"만 신경 쓰면 됩니다.
# - 토큰 사용량 한도 (12-17)
#     1) 답 1번 길이     : maxOutputTokens = .env 의 AI_MAX_OUTPUT_TOKENS
#     2) 하루 호출 횟수  : AI_DAILY_CALL_LIMIT 를 넘으면 Gemini 에 보내지 않음
#     3) 하루 토큰 합계  : AI_DAILY_TOKEN_LIMIT 를 넘으면 Gemini 에 보내지 않음
#   사용량은 Gemini 응답의 usageMetadata(이번 호출에 쓴 토큰 수)를 더해서 셉니다.
#   주의: 메모리(파이썬 변수)에 세므로 서버를 다시 켜면 0 부터 다시 셉니다.
#         또 토큰 한도는 "보내기 전"에 검사하므로 마지막 1번만큼은 한도를 조금 넘을 수 있습니다.
#
# [외부 라이브러리] 없음
#   - 공공 API 수집기처럼 기본 내장 모듈 urllib 로 호출합니다. (pip install 필요 없음)
#   - 구글 공식 SDK(pip install google-genai)를 써도 되지만, 요청 하나만 보내면 돼서 쓰지 않았습니다.
# =============================================================================

# --- 기본 내장 모듈 ---
import json  # 파이썬 dict ↔ JSON 문자열 바꾸기
import threading  # threading.Lock : 여러 요청이 동시에 사용량을 고칠 때 숫자가 엉키지 않게 막는 자물쇠
import urllib.error  # HTTPError(4xx·5xx 응답), URLError(접속 실패)
import urllib.request  # 인터넷 주소로 요청 보내기
from datetime import date  # 오늘 날짜 (날짜가 바뀌면 사용량을 0 으로)

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings  # .env 의 GEMINI_API_KEY, GEMINI_MODEL, AI_TIMEOUT

# .env 에 GEMINI_MODEL 이 비어 있을 때 쓰는 모델
#   2026-12-16 같은 키로 시험한 결과
#     gemini-3.5-flash-lite : 2~3초에 정상 응답 (두 번 모두)
#     gemini-3.8-flash      : 503(사용자 많음), 45초 시간 초과
#     gemini-flash-latest   : 60초 시간 초과
#   → 짧은 브리핑에는 빠르고 안정적인 flash-lite 가 맞습니다.
DEFAULT_MODEL = "gemini-3.5-flash-lite"

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class AIError(Exception):
    """AI 호출이 어떤 이유로든 실패했을 때 올리는 예외. 메시지는 한국어 원인 (키 값은 넣지 않음)."""


class AINotSent(AIError):
    """Gemini 에 요청을 보내기도 전에 멈춘 실패. (키 없음, 우리 하루 호출·토큰 한도 소진)

    - class 자식(AIError) : AIError 를 물려받음 → `except AIError` 로도 잡히고, 따로 골라 잡을 수도 있음
    - 왜 따로 두나? services/briefing.py 는 "실제로 보낸 호출"만 지점 횟수로 셉니다.
      이 예외가 오면 요청이 나가지 않은 것이므로 지점 횟수를 되돌립니다. (12-17)
    """


def current_model() -> str:
    """지금 쓰는 모델 이름. .env 의 GEMINI_MODEL 이 비어 있으면 DEFAULT_MODEL."""
    return settings.gemini_model or DEFAULT_MODEL


# -----------------------------------------------------------------------------
# 오늘 사용량 장부
# -----------------------------------------------------------------------------
# calls         : 오늘 Gemini 에 보낸 횟수 (실패한 호출도 포함. 429 도 구글 쪽 횟수에 잡힐 수 있어서)
# prompt_tokens : 보낸 대본의 토큰 합계 (usageMetadata.promptTokenCount)
# output_tokens : 받은 답의 토큰 합계  (usageMetadata.totalTokenCount - promptTokenCount
#                 → 모델이 속으로 생각한 토큰(thoughtsTokenCount)이 있으면 그것까지 포함)
# blocked       : 한도 때문에 보내지 않고 막은 횟수
_usage: dict = {"date": date.today(), "calls": 0, "prompt_tokens": 0, "output_tokens": 0, "blocked": 0}
_usage_lock = threading.Lock()


def _reset_if_new_day() -> None:
    """날짜가 바뀌었으면 장부를 0 으로. (반드시 _usage_lock 을 잡은 상태에서 부름)"""
    today = date.today()
    if _usage["date"] != today:
        _usage.update(date=today, calls=0, prompt_tokens=0, output_tokens=0, blocked=0)


def usage_today() -> dict:
    """오늘 사용량과 한도를 돌려줍니다. (/api/health 에서 보여 줌)"""
    with _usage_lock:
        _reset_if_new_day()
        snapshot = dict(_usage)  # dict(...) : 복사본. 밖에서 고쳐도 장부 원본은 그대로
    snapshot["date"] = snapshot["date"].isoformat()  # date → "2026-12-17" 글자 (JSON 으로 보내기 쉽게)
    snapshot["total_tokens"] = snapshot["prompt_tokens"] + snapshot["output_tokens"]
    snapshot["limits"] = {
        "max_output_tokens": settings.ai_max_output_tokens,
        "daily_calls": settings.ai_daily_call_limit or None,   # 0 → None(제한 없음)으로 표시
        "daily_tokens": settings.ai_daily_token_limit or None,
    }
    return snapshot


def _reserve_call() -> None:
    """보내기 전에 오늘 한도가 남았는지 확인하고, 남았으면 호출 횟수를 1 올립니다.

    - 검사와 +1 을 자물쇠 안에서 한 번에 해야 합니다.
      (따로 하면 요청 두 개가 동시에 "1번 남았네" 하고 둘 다 보낼 수 있음)
    - 한도가 0 이면 그 항목은 제한하지 않습니다.
    """
    with _usage_lock:
        _reset_if_new_day()
        used_tokens = _usage["prompt_tokens"] + _usage["output_tokens"]
        if settings.ai_daily_call_limit and _usage["calls"] >= settings.ai_daily_call_limit:
            _usage["blocked"] += 1
            raise AINotSent(f"오늘 호출 한도 소진 ({_usage['calls']}/{settings.ai_daily_call_limit}회)")
        if settings.ai_daily_token_limit and used_tokens >= settings.ai_daily_token_limit:
            _usage["blocked"] += 1
            raise AINotSent(f"오늘 토큰 한도 소진 ({used_tokens}/{settings.ai_daily_token_limit})")
        _usage["calls"] += 1


def _record_tokens(data: dict) -> None:
    """응답의 usageMetadata 에서 이번에 쓴 토큰 수를 장부에 더합니다.

    usageMetadata 모양 (예):
        {"promptTokenCount": 250, "candidatesTokenCount": 80, "totalTokenCount": 330}
    """
    meta = data.get("usageMetadata") or {}  # 없으면 빈 dict → 아래 .get 이 0 을 돌려줌
    prompt_tokens = meta.get("promptTokenCount", 0)
    total_tokens = meta.get("totalTokenCount", prompt_tokens + meta.get("candidatesTokenCount", 0))
    with _usage_lock:
        _reset_if_new_day()
        _usage["prompt_tokens"] += prompt_tokens
        _usage["output_tokens"] += total_tokens - prompt_tokens


def generate(prompt: str) -> str:
    """대본(prompt)을 Gemini 에 보내고 답 문장을 돌려줍니다. 실패하면 AIError.

    보내는 JSON 모양:
        {"contents": [{"parts": [{"text": "대본"}]}],
         "generationConfig": {"temperature": 0.3, "maxOutputTokens": 300}}
      - contents         : 대화 내용. 우리는 질문 한 번이라 한 덩어리만 보냄
      - temperature 0.3  : 낮을수록 같은 질문에 비슷한 답 (0~2). 안내문이라 들쭉날쭉하지 않게 낮춤
      - maxOutputTokens  : 답의 최대 길이(토큰). .env 의 AI_MAX_OUTPUT_TOKENS (기본 300)
                           이 길이에 닿으면 모델이 문장 중간에서 멈춤 → 아래에서 실패로 처리
    받는 JSON 모양 (필요한 부분만):
        {"candidates": [{"content": {"parts": [{"text": "답 문장"}]}, "finishReason": "STOP"}],
         "usageMetadata": {"promptTokenCount": ..., "totalTokenCount": ...}}
    """
    if not settings.gemini_api_key:
        raise AINotSent(".env 에 GEMINI_API_KEY 가 없습니다.")

    # 오늘 한도가 남았는지 먼저 확인 (소진이면 여기서 AINotSent → 네트워크 요청 없이 기본 문장)
    _reserve_call()

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": settings.ai_max_output_tokens},
    }
    request = urllib.request.Request(
        API_URL.format(model=current_model()),
        data=json.dumps(body).encode("utf-8"),  # dict → JSON 문자열 → 바이트 (data 가 있으면 POST 로 보냄)
        headers={"x-goog-api-key": settings.gemini_api_key, "Content-Type": "application/json"},
    )

    try:
        # timeout : 이 시간(초) 안에 응답이 없으면 TimeoutError → 화면이 AI 때문에 오래 멈추지 않게
        with urllib.request.urlopen(request, timeout=settings.ai_timeout) as response:
            data = json.load(response)  # 응답 JSON → dict
    except urllib.error.HTTPError as e:
        # HTTP 상태 코드별로 학습자가 원인을 알기 쉬운 문장으로 바꿈
        reasons = {
            400: "요청 형식 오류 또는 잘못된 키",
            403: "키 권한 없음",
            404: f"없는 모델 이름 ({current_model()})",
            429: "무료 등급 호출 한도 초과 (잠시 뒤 다시 됨)",
            503: "모델 서버 혼잡 (잠시 뒤 다시 됨)",
        }
        raise AIError(f"HTTP {e.code}: {reasons.get(e.code, 'AI 서버 오류')}") from e
        # from e : 원래 오류를 함께 붙여 둠 (디버깅할 때 원인을 따라갈 수 있게)
    except TimeoutError as e:
        raise AIError(f"{settings.ai_timeout:g}초 안에 응답이 없음") from e
    except urllib.error.URLError as e:
        raise AIError(f"접속 실패 (인터넷 연결 확인): {e.reason}") from e

    # 응답이 왔으면 답이 쓸모 있든 없든 토큰은 쓴 것이므로 먼저 장부에 적음
    _record_tokens(data)

    # 답 문장 꺼내기. 안전 필터 등으로 답이 비어 오면 candidates 나 parts 가 없을 수 있음
    try:
        candidate = data["candidates"][0]
        parts = candidate["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts).strip()
    except (KeyError, IndexError) as e:  # 키가 없거나 목록이 비었을 때
        raise AIError("응답에 문장이 없음") from e
    if not text:
        raise AIError("빈 문장이 옴")
    # finishReason "MAX_TOKENS" : maxOutputTokens 에 닿아 문장 중간에서 끊김 → 잘린 문장은 화면에 안 씀
    if candidate.get("finishReason") == "MAX_TOKENS":
        raise AIError(f"답이 {settings.ai_max_output_tokens}토큰에서 잘림 (AI_MAX_OUTPUT_TOKENS 를 늘리세요)")
    return text
