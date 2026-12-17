# =============================================================================
# tests/conftest.py : 모든 테스트가 함께 쓰는 준비물(fixture)
# -----------------------------------------------------------------------------
# - conftest.py 는 pytest 가 자동으로 읽는 특별한 파일입니다. import 하지 않아도
#   여기서 만든 fixture 를 테스트 함수의 매개변수 이름으로 받아 쓸 수 있습니다.
#       def test_무엇(fake_gemini):   ← pytest 가 fake_gemini fixture 를 만들어 넣어 줌
# - fixture : 테스트 전에 준비하고(yield 앞), 테스트가 끝나면 정리하는(yield 뒤) 함수
#   autouse=True 를 붙이면 매개변수로 받지 않아도 모든 테스트에 자동으로 적용됩니다.
# - monkeypatch : pytest 내장 fixture. 테스트 동안만 값·함수를 바꿔치기하고, 끝나면 원래대로 되돌림
#
# 이 파일의 원칙 3가지
#   1) 진짜 인터넷 호출 금지  : Gemini·공공 API 를 실제로 부르면 토큰·호출 한도를 쓰고,
#                              결과가 그때그때 달라져서 테스트가 믿을 수 없게 됩니다.
#                              → urlopen 을 막아 두고, 필요한 테스트만 가짜 응답(fake_gemini 등)을 씀
#   2) .env 값에 기대지 않기 : 테스트마다 설정값을 정해 두어 누구 컴퓨터에서 돌려도 같은 결과
#   3) 실제 DB 는 바꾸지 않기 : DB 테스트는 끝나면 rollback(취소)해서 원래 데이터가 그대로 남음
#
# [외부 라이브러리] 설치: pip install pytest httpx
#   - pytest 9.2.0  : 테스트 실행기. test_ 로 시작하는 파일·함수를 찾아 실행하고 결과를 알려 줌
#   - httpx  0.29.0 : FastAPI 의 TestClient 가 안에서 쓰는 HTTP 라이브러리 (직접 import 하지는 않음)
#   - (함께 설치됨) iniconfig 2.3.1, pluggy 1.7.0, packaging 26.4, Pygments 2.21.0, colorama 0.4.6,
#                   httpcore 1.0.9, certifi 2026.11.20 : pytest·httpx 가 안에서 쓰는 도구
# =============================================================================

# --- 기본 내장 모듈 ---
import io  # io.BytesIO : 바이트를 "파일처럼" 읽게 해 주는 상자 (가짜 HTTP 응답 만들 때 씀)
import json
import urllib.error
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

# --- 외부 라이브러리 ---
import pytest

# --- 우리 프로젝트 모듈 ---
from app.common import ai_client
from app.core.config import settings
from app.services import briefing

KST = ZoneInfo("Asia/Seoul")

# 테스트에서 쓰는 가짜 Gemini 키. 진짜 키가 아니므로 화면·로그에 나와도 괜찮음
TEST_GEMINI_KEY = "test-gemini-key-0000"


# =============================================================================
# 1) 모든 테스트에 자동 적용 (autouse)
# =============================================================================
def _no_internet(*args, **kwargs):
    """urlopen 대신 들어가는 함수. 호출되면 바로 실패 → 실수로 진짜 API 를 부르는 테스트를 잡아냄."""
    raise RuntimeError("테스트 중에는 실제 인터넷 호출을 할 수 없습니다. (가짜 응답 fixture 를 쓰세요)")


@pytest.fixture(autouse=True)
def block_internet(monkeypatch):
    """모든 테스트에서 urllib.request.urlopen 을 막습니다.

    - ai_client.py 와 collectors/common.py 는 둘 다 `urllib.request.urlopen(...)` 처럼
      "모듈.함수" 모양으로 부르기 때문에, 모듈의 urlopen 하나만 바꾸면 두 곳 모두 막힙니다.
    """
    monkeypatch.setattr(urllib.request, "urlopen", _no_internet)


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    """설정값을 테스트용으로 고정합니다. (.env 에 무엇이 들어 있든 같은 결과가 나오게)

    - 테스트 안에서 다른 값이 필요하면 monkeypatch.setattr(settings, "이름", 값) 으로 또 바꾸면 됩니다.
    """
    values = {
        "gemini_api_key": TEST_GEMINI_KEY,
        "gemini_model": "",              # 비워 두면 ai_client.DEFAULT_MODEL
        "ai_timeout": 15.0,
        "ai_max_output_tokens": 300,
        "ai_daily_calls_per_spot": 2,
        "ai_daily_call_limit": 50,
        "ai_daily_token_limit": 100_000,
        "collect_on_startup": False,     # API 테스트에서 서버 시작 수집이 돌지 않게
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture(autouse=True)
def reset_ai_state():
    """ai_client·briefing 은 사용량과 저장 문장을 모듈 변수(메모리)에 기억합니다.

    앞 테스트의 기록이 다음 테스트에 남으면 결과가 순서에 따라 달라지므로, 테스트마다 비웁니다.
    """
    def reset():
        ai_client._usage.update(date=date.today(), calls=0, prompt_tokens=0, output_tokens=0, blocked=0)
        briefing._cache.clear()
        briefing._spot_calls.clear()
        briefing._spot_calls_date = date.today()
        briefing.last_call.update(at=None, ok=None, error=None)

    reset()
    yield  # 여기서 테스트가 실행됨
    reset()


# =============================================================================
# 2) 가짜 Gemini
# =============================================================================
class FakeGemini:
    """urlopen 자리에 들어가서 Gemini 인 척 답하는 가짜.

    - 미리 넣어 둔 답(reply)·실패(fail_http, timeout)를 순서대로 하나씩 꺼내 씁니다.
    - 넣어 둔 것이 없으면 default 답을 씁니다.
    - requests 에 받은 요청을 모두 적어 둬서 "몇 번 불렸나, 무엇을 보냈나"를 검사할 수 있습니다.
    """

    def __init__(self):
        self.queue = []      # 앞으로 돌려줄 응답들 (먼저 넣은 것부터)
        self.requests = []   # 받은 요청 기록: {"url", "headers", "body", "timeout"}
        self.default_text = "애월 바다는 지금 좋음 등급입니다. 파고가 낮아 활동하기 좋습니다."

    # --- 응답 미리 넣기 -------------------------------------------------------
    def reply(self, text, finish="STOP", prompt_tokens=150, total_tokens=200):
        """정상 답 하나를 넣어 둠. 토큰 수도 정할 수 있음 (usageMetadata)."""
        body = {
            "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": prompt_tokens, "totalTokenCount": total_tokens},
        }
        self.queue.append(("json", body))
        return self  # self 를 돌려주면 fake.reply(...).reply(...) 처럼 이어 쓸 수 있음

    def raw(self, body: dict):
        """모양이 이상한 응답 등, JSON 본문을 그대로 넣어 둠."""
        self.queue.append(("json", body))
        return self

    def fail_http(self, code):
        """HTTP 오류(429, 503 …) 하나를 넣어 둠."""
        self.queue.append(("http", code))
        return self

    def timeout(self):
        """시간 초과 하나를 넣어 둠."""
        self.queue.append(("timeout", None))
        return self

    # --- urlopen 대신 불리는 부분 ---------------------------------------------
    def __call__(self, request, timeout=None):
        """urllib.request.urlopen(request, timeout=...) 과 같은 모양으로 불림."""
        self.requests.append({
            "url": request.full_url,
            "headers": {k.lower(): v for k, v in request.header_items()},  # 헤더 이름을 소문자로 맞춤
            "body": json.loads(request.data),
            "timeout": timeout,
        })
        kind, value = self.queue.pop(0) if self.queue else ("json", None)
        if kind == "http":
            # HTTPError(주소, 코드, 메시지, 헤더, 본문) : 서버가 4xx·5xx 로 답했을 때 나는 예외
            raise urllib.error.HTTPError(request.full_url, value, "fake error", {}, io.BytesIO(b"{}"))
        if kind == "timeout":
            raise TimeoutError("fake timeout")
        if value is None:  # 넣어 둔 답이 없으면 기본 답
            self.reply(self.default_text)
            kind, value = self.queue.pop()
        # BytesIO 는 with 문과 .read() 를 지원해서 진짜 응답처럼 json.load(response) 가 됨
        return io.BytesIO(json.dumps(value).encode("utf-8"))

    @property
    def count(self) -> int:
        """Gemini 에 실제로 요청이 간 횟수."""
        return len(self.requests)


@pytest.fixture
def fake_gemini(monkeypatch):
    """가짜 Gemini 를 urlopen 자리에 끼워 넣고 돌려줍니다."""
    fake = FakeGemini()
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return fake


# =============================================================================
# 3) 지점 상태(status) 만들기 도우미
# =============================================================================
@pytest.fixture
def make_status():
    """services/status.py 의 build_status 결과와 같은 모양의 dict 를 DB 없이 만듭니다.

    사용 예) status = make_status(wave_height=1.8, level="위험")
    """
    def _make(**changes):
        status = {
            "spot": "애월",
            "point_id": "beach_애월",
            "city": "제주시",
            "level": "좋음",
            "wave_height": 0.5,
            "wind_speed": 3.0,
            "wind_dir_name": "북서",
            "water_temp": 16.24,
            "air_temp": 9.0,
            "sky": "맑음",
            "rain_type": "없음",
            "rain_prob": 10.0,
            "next_high_tide": {"at": datetime(2026, 12, 17, 15, 30, tzinfo=KST), "level": 250},
            "next_low_tide": {"at": datetime(2026, 12, 17, 21, 40, tzinfo=KST), "level": 40},
            "warnings": [],
            "stale": False,
            "freshness": {
                "short_forecast": {"last_success_at": None, "stale": False},
                "weather_warning": {"last_success_at": None, "stale": False},
            },
        }
        status.update(changes)
        status.setdefault("briefing", f"{status['spot']} 기본 문장")  # build_status 가 넣어 두는 기본 문장 대신
        return status

    return _make


# =============================================================================
# 4) 실제 DB 가 필요한 테스트 (@pytest.mark.db)
# =============================================================================
_db_state: dict = {}  # DB 접속 확인 결과를 한 번만 저장 (테스트마다 접속을 시도하면 느림)


def _db_error() -> str | None:
    """DB 에 접속할 수 있으면 None, 아니면 이유 문장."""
    if "error" not in _db_state:
        try:
            from app.core.database import check_connection
            check_connection()
            _db_state["error"] = None
        except Exception as e:  # noqa: BLE001  ← 접속 실패의 종류는 상관없이 모두 "DB 없음"
            _db_state["error"] = f"DB 접속 실패 ({type(e).__name__}) → DB 테스트를 건너뜁니다"
    return _db_state["error"]


@pytest.fixture(autouse=True)
def skip_without_db(request):
    """@pytest.mark.db 가 붙은 테스트는 DB 가 꺼져 있으면 실패 대신 건너뜁니다(skip).

    - request.node : 지금 실행하는 테스트. get_closest_marker("db") 로 db 표시가 있는지 확인
    """
    if request.node.get_closest_marker("db") and _db_error():
        pytest.skip(_db_error())


@pytest.fixture
def db_session():
    """실제 DB 에 연결된 세션. 테스트가 끝나면 모든 변경을 취소(rollback)합니다."""
    from app.core.database import SessionLocal
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def rollback_sessionmaker():
    """"commit 해도 실제로는 저장되지 않는" 세션 공장. 수집기(run_collector) 테스트용.

    - 연결 하나를 열고 바깥 트랜잭션을 시작합니다. (outer = conn.begin())
    - join_transaction_mode="create_savepoint" : 이 공장이 만든 세션은 commit 할 때
      진짜 commit 대신 "저장점(SAVEPOINT)"만 확정합니다. 바깥 트랜잭션은 여전히 열려 있음
    - 테스트가 끝나면 바깥 트랜잭션을 rollback → 테스트 중 지우고 넣은 것이 모두 사라짐
    """
    from sqlalchemy.orm import sessionmaker

    from app.core.database import engine
    conn = engine.connect()
    outer = conn.begin()
    factory = sessionmaker(
        bind=conn, join_transaction_mode="create_savepoint", autoflush=False, expire_on_commit=False,
    )
    try:
        yield factory
    finally:
        outer.rollback()
        conn.close()
