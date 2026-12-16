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
#   키 없음, 시간 초과, 한도 초과(429), 서버 혼잡(503), 빈 응답 …
#   → 부르는 쪽(services/briefing.py)은 "실패하면 기본 문장"만 신경 쓰면 됩니다.
#
# [외부 라이브러리] 없음
#   - 공공 API 수집기처럼 기본 내장 모듈 urllib 로 호출합니다. (pip install 필요 없음)
#   - 구글 공식 SDK(pip install google-genai)를 써도 되지만, 요청 하나만 보내면 돼서 쓰지 않았습니다.
# =============================================================================

# --- 기본 내장 모듈 ---
import json  # 파이썬 dict ↔ JSON 문자열 바꾸기
import urllib.error  # HTTPError(4xx·5xx 응답), URLError(접속 실패)
import urllib.request  # 인터넷 주소로 요청 보내기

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


def current_model() -> str:
    """지금 쓰는 모델 이름. .env 의 GEMINI_MODEL 이 비어 있으면 DEFAULT_MODEL."""
    return settings.gemini_model or DEFAULT_MODEL


def generate(prompt: str) -> str:
    """대본(prompt)을 Gemini 에 보내고 답 문장을 돌려줍니다. 실패하면 AIError.

    보내는 JSON 모양:
        {"contents": [{"parts": [{"text": "대본"}]}],
         "generationConfig": {"temperature": 0.3, "maxOutputTokens": 300}}
      - contents         : 대화 내용. 우리는 질문 한 번이라 한 덩어리만 보냄
      - temperature 0.3  : 낮을수록 같은 질문에 비슷한 답 (0~2). 안내문이라 들쭉날쭉하지 않게 낮춤
      - maxOutputTokens  : 답의 최대 길이(토큰). 2~3문장이면 100 안팎이라 넉넉히 300
    받는 JSON 모양 (필요한 부분만):
        {"candidates": [{"content": {"parts": [{"text": "답 문장"}]}}], ...}
    """
    if not settings.gemini_api_key:
        raise AIError(".env 에 GEMINI_API_KEY 가 없습니다.")

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 300},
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

    # 답 문장 꺼내기. 안전 필터 등으로 답이 비어 오면 candidates 나 parts 가 없을 수 있음
    try:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part.get("text", "") for part in parts).strip()
    except (KeyError, IndexError) as e:  # 키가 없거나 목록이 비었을 때
        raise AIError("응답에 문장이 없음") from e
    if not text:
        raise AIError("빈 문장이 옴")
    return text
