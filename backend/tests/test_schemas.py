# =============================================================================
# tests/test_schemas.py : 응답 모양(schemas/)과 주방장이 차린 접시가 맞는지
# -----------------------------------------------------------------------------
# - response_model 은 양식에 없는 칸을 "조용히 빼고" 내보냅니다.
#   주방장(services)이 새 값을 추가하고 양식(schemas)을 안 고치면, 오류 없이 화면에서만 그 값이 사라집니다.
#   그래서 "주방장이 만든 키 = 양식의 칸"인지 직접 비교해 둡니다.
# - DB 가 꺼졌을 때도 점검표가 양식 검사를 통과해서 200 으로 나오는지 확인합니다.
#   (양식이 너무 빡빡하면 고장 상황에서 점검표까지 500 오류가 나 버림)
#
# [외부 라이브러리] pytest, httpx (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 외부 라이브러리 ---
import pytest
from fastapi.testclient import TestClient

# --- 우리 프로젝트 모듈 ---
from app.main import app
from app.schemas.health import Health
from app.schemas.status import SpotStatus, SpotSummary, WarningStatus
from app.services import health as health_service


def test_docs_show_response_models():
    """/docs 가 읽는 API 설명서(openapi.json)에 응답 모양 4개가 들어 있어야 합니다."""
    spec = TestClient(app).get("/openapi.json").json()
    names = set(spec["components"]["schemas"])
    assert {"SpotStatus", "SpotSummary", "WarningStatus", "Health"} <= names

    def ref(path):  # 그 주소의 200 응답이 가리키는 모양
        return spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]

    assert ref("/api/status")["$ref"].endswith("/SpotStatus")
    assert ref("/api/spots")["items"]["$ref"].endswith("/SpotSummary")
    assert ref("/api/warnings")["$ref"].endswith("/WarningStatus")
    assert ref("/api/health")["$ref"].endswith("/Health")
    assert "404" in spec["paths"]["/api/status"]["get"]["responses"]


def test_spot_summary_is_part_of_status():
    """목록 카드의 칸은 상세 상태에 모두 들어 있어야 합니다. (상속으로 보장)"""
    assert set(SpotSummary.model_fields) <= set(SpotStatus.model_fields)


def test_health_when_db_is_down(monkeypatch):
    """DB 접속이 실패해도 점검표는 200 + degraded 로, 양식 검사를 통과해야 합니다."""
    def broken():
        raise ConnectionError("DB 꺼짐")
    monkeypatch.setattr(health_service, "check_connection", broken)

    response = TestClient(app).get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["db"] == {"status": "error", "database": None, "user": None, "error": "ConnectionError"}


def test_health_keys_match_schema(monkeypatch):
    """주방장이 만든 점검표의 키와 양식의 칸이 같아야 합니다. (새 값을 넣고 양식을 안 고치면 실패)"""
    monkeypatch.setattr(health_service, "check_connection", lambda: {"database": "d", "user": "u"})
    data = health_service.get_health()
    assert set(data) == set(Health.model_fields)
    assert set(data["ai"]) == set(Health.model_fields["ai"].annotation.model_fields)
    # .annotation : 그 칸의 자료형(여기서는 AiHealth 클래스)
    Health.model_validate(data)  # 양식 검사를 통과해야 함 (실패하면 예외)


@pytest.mark.db
def test_status_keys_match_schema(db_session):
    """주방장이 만든 지점 상태·특보 dict 의 키가 양식의 칸과 같아야 합니다."""
    from app.repositories import point_repo
    from app.services import status as status_service

    name = point_repo.find_all(db_session)[0].name
    status = status_service.get_spot_status(db_session, name)
    assert set(status) == set(SpotStatus.model_fields)

    spots = status_service.get_all_spots(db_session)
    assert set(spots[0]) == set(SpotSummary.model_fields)

    warnings = status_service.get_warning_status(db_session)
    assert set(warnings) == set(WarningStatus.model_fields)
