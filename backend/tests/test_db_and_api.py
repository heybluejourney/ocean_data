# =============================================================================
# tests/test_db_and_api.py : 창고 직원(repositories)과 카운터(API) - 실제 DB 사용
# -----------------------------------------------------------------------------
# - 실제 ocean_data DB 에서 읽기만 합니다. (쓰는 테스트는 test_run_collector.py)
# - API 는 FastAPI 의 TestClient 로 부릅니다. 서버(uvicorn)를 켜지 않고도 요청을 보내 볼 수 있습니다.
#     client.get("/api/health") → 실제 서버에 요청한 것처럼 응답(response)을 돌려줌
#   with TestClient(app) 로 쓰지 않으면 lifespan(서버 시작 수집)이 돌지 않습니다.
#   (conftest.py 에서 COLLECT_ON_STARTUP 도 False 로 꺼 둠 → 공공 API 를 부르지 않음)
# - /api/status 는 AI 브리핑을 부르므로 가짜 Gemini(fake_gemini)를 씁니다. → 진짜 토큰 안 씀
# - DB 의 데이터는 서버 시작 수집 때마다 바뀌므로 "정확한 값"이 아니라 "모양과 규칙"을 확인합니다.
#
# [외부 라이브러리] pytest, httpx (설치·버전은 conftest.py 참고)
#   - fastapi.testclient.TestClient : FastAPI 에 들어 있는 테스트용 손님. 안에서 httpx 를 씀
# =============================================================================

# --- 외부 라이브러리 ---
import pytest
from fastapi.testclient import TestClient

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings
from app.main import app
from app.repositories import log_repo, point_repo
from app.services import status as status_service
from collectors.startup import JOBS

pytestmark = pytest.mark.db

LEVELS = {"금지", "위험", "현장확인필요", "좋음"}


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def spot_names(db_session) -> list[str]:
    return [p.name for p in point_repo.find_all(db_session)]


# -----------------------------------------------------------------------------
# 창고 직원 (repositories)
# -----------------------------------------------------------------------------
def test_points(db_session):
    points = point_repo.find_all(db_session)
    assert len(points) == 24
    assert len({p.name for p in points}) == 24             # 이름이 겹치지 않음 (find_by_name 이 이름으로 찾으므로)
    assert {p.city for p in points} == {"제주시", "서귀포시"}
    for p in points:
        assert 33.0 < float(p.latitude) < 34.0 and 126.0 < float(p.longitude) < 127.1  # 제주 범위


def test_find_point(db_session, spot_names):
    point = point_repo.find_by_name(db_session, spot_names[0])
    assert point.name == spot_names[0]
    assert point_repo.find_by_id(db_session, point.point_id).name == point.name
    assert point_repo.find_by_name(db_session, "없는지점") is None


def test_collect_log_has_every_collector(db_session):
    """서버 시작 수집이 한 번이라도 돌았다면 수집기 13개가 모두 장부에 있어야 합니다."""
    logged = {entry.api_name for entry in log_repo.find_all(db_session)}
    missing = {job.api_name for job in JOBS} - logged
    assert not missing, f"장부에 없는 수집기: {missing}"


# -----------------------------------------------------------------------------
# 주방장 (services) : 24곳 모두 상태를 만들 수 있는지
# -----------------------------------------------------------------------------
def test_every_spot_builds_status(db_session, spot_names):
    """한 곳이라도 값이 비어 오류가 나면 그 지점 화면이 깨지므로, 24곳을 모두 돌려 봅니다.

    인터넷이 막혀 있어(conftest) AI 는 실패하고 기본 문장이 나와야 정상입니다.
    """
    for name in spot_names:
        status = status_service.get_spot_status(db_session, name)
        assert status["spot"] == name
        assert status["level"] in LEVELS
        assert status["briefing_source"] == "기본 문장"
        assert status["briefing"].startswith(f"{name} 바다는 지금 '{status['level']}'")


# -----------------------------------------------------------------------------
# 카운터 (API)
# -----------------------------------------------------------------------------
def test_api_health(client, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "secret-key-must-not-leak")
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()  # .json() : 응답 본문(JSON 글자)을 dict 로
    assert body["status"] == "ok"
    assert body["db"]["status"] == "ok"
    assert body["ai"]["status"] == "ok"
    assert body["ai"]["spot_call_limit"] == 2
    assert body["ai"]["usage_today"]["limits"]["max_output_tokens"] == 300
    assert "secret-key-must-not-leak" not in response.text   # 키는 응답 어디에도 나오면 안 됨


def test_api_spots(client):
    response = client.get("/api/spots")
    assert response.status_code == 200
    spots = response.json()
    assert len(spots) == 24
    assert all(s["level"] in LEVELS for s in spots)
    assert "briefing" not in spots[0]   # 목록에서는 AI 브리핑을 만들지 않음 (호출 한도 절약)


def test_api_spots_does_not_call_ai(client, fake_gemini):
    client.get("/api/spots")
    assert fake_gemini.count == 0


def test_api_status_with_ai(client, fake_gemini, spot_names):
    name = spot_names[0]
    first = client.get("/api/status", params={"spot": name})   # params : 주소 뒤 ?spot=... 를 만들어 줌
    assert first.status_code == 200
    body = first.json()
    # 아래 fake_gemini fixture 가 답에 네 등급 글자를 모두 넣어 두어서 규칙 검사(clean_briefing)를 통과함
    assert body["briefing_source"] == "AI", body["briefing"]   # assert 조건, 메시지 : 실패하면 메시지를 보여 줌
    assert body["briefing"] == fake_gemini.default_text
    assert fake_gemini.count == 1

    second = client.get("/api/status", params={"spot": name})
    assert second.json()["briefing"] == body["briefing"]
    assert fake_gemini.count == 1   # 재료가 그대로라 다시 부르지 않음


@pytest.fixture
def fake_gemini(fake_gemini):
    """이 파일에서는 가짜 Gemini 답에 네 등급 글자를 모두 넣어, 어느 등급이 나와도 규칙 검사를 통과하게 함."""
    fake_gemini.default_text = "지금 등급은 금지 위험 현장확인필요 좋음 중 하나입니다."
    return fake_gemini


def test_api_status_unknown_spot(client):
    response = client.get("/api/status", params={"spot": "없는지점"})
    assert response.status_code == 404
    assert "없는 지점" in response.json()["detail"]


def test_api_status_missing_param(client):
    assert client.get("/api/status").status_code == 422   # ?spot= 을 빠뜨리면 FastAPI 가 422


def test_api_warnings(client):
    response = client.get("/api/warnings")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["active"], list)
    assert isinstance(body["typhoons"], list)
    assert isinstance(body["stale"], bool)


def test_frontend_page(client):
    """화면(frontend/index.html)도 같은 서버에서 열려야 합니다."""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
