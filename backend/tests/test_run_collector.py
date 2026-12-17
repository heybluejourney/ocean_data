# =============================================================================
# tests/test_run_collector.py : 수집기 공통 흐름 run_collector (collectors/common.py) - 실제 DB 사용
# -----------------------------------------------------------------------------
# 확인하는 약속 (note/4-0.DB_collect.md)
#   1) 성공하면 테이블을 통째로 새 행으로 바꾸고, collect_log 에 성공을 적는다
#   2) 실패하면 기존 행은 그대로 두고, collect_log 에는 실패만 적는다 (마지막 성공 시각도 그대로)
#   3) 0건이면 기존 데이터를 지우지 않는다 (allow_empty=True 인 특보·태풍만 예외)
#   4) 저장 도중 DB 오류가 나도 지우기까지 함께 취소된다 (한 트랜잭션)
#   5) 오류 메시지에 API 키가 남지 않는다
#
# 실제 DB 는 바뀌지 않습니다.
#   rollback_sessionmaker(conftest.py) 가 만든 세션은 commit 해도 "저장점"까지만 확정되고,
#   테스트가 끝나면 바깥 트랜잭션을 통째로 취소합니다. 진짜 jeju_cctv·collect_log 는 그대로 남습니다.
#   테스트용 api_name 은 "pytest_cctv" 로 따로 써서 진짜 기록과 섞이지 않게 했습니다.
#
# [외부 라이브러리] pytest, SQLAlchemy (설치·버전은 conftest.py, app/core/database.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime
from decimal import Decimal

# --- 외부 라이브러리 ---
import pytest
from sqlalchemy import func, select

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings
from app.models import CollectLog, JejuCctv
from collectors import common
from collectors.common import CollectError, run_collector

# 이 파일의 모든 테스트에 db 표시 → DB 가 꺼져 있으면 건너뜀
#   pytestmark : 파일 전체에 표시를 붙이는 pytest 의 약속된 변수 이름
pytestmark = pytest.mark.db

API_NAME = "pytest_cctv"
FAKE_KEY = "Secret+Key/123=="


def cctv_row(code: str, collected_at: datetime) -> dict:
    """jeju_cctv 한 행 (collectors/cctv.py 의 clean() 결과와 같은 모양)."""
    return {
        "cctv_code": code, "spot_name": f"테스트 {code}", "spot_type": None,
        "latitude": Decimal("33.5"), "longitude": Decimal("126.5"),
        "stream_url": None, "is_active": True, "collected_at": collected_at,
    }


@pytest.fixture
def db(rollback_sessionmaker, monkeypatch):
    """run_collector 가 쓰는 SessionLocal 을 "취소되는 세션 공장"으로 바꿔 끼웁니다.

    돌려주는 값: 테스트에서 결과를 확인할 때 쓰는 세션 하나 (같은 연결이라 저장점 안의 변경이 보임)
    """
    monkeypatch.setattr(common, "SessionLocal", rollback_sessionmaker)
    monkeypatch.setattr(settings, "data_go_kr_api_key", FAKE_KEY)
    with rollback_sessionmaker() as session:
        yield session


def codes(session) -> list[str]:
    """지금 jeju_cctv 에 들어 있는 cctv_code 목록 (정렬)."""
    session.expire_all()  # 세션이 기억한 옛 값 대신 DB 를 다시 읽게 함
    return sorted(session.scalars(select(JejuCctv.cctv_code)).all())


def log(session) -> CollectLog | None:
    session.expire_all()
    return session.get(CollectLog, API_NAME)


def fill(rows_codes):
    """fetch_rows 자리에 넣을 함수를 만들어 줌. 받은 수집 시각을 각 행에 넣음."""
    return lambda collected_at: [cctv_row(code, collected_at) for code in rows_codes]


def fail_with(error: Exception):
    def fetch_rows(collected_at):
        raise error
    return fetch_rows


# -----------------------------------------------------------------------------
def test_success_replaces_all_rows(db):
    assert run_collector(API_NAME, JejuCctv, fill(["T1", "T2"])) == 2
    assert codes(db) == ["T1", "T2"]   # 원래 있던 진짜 CCTV 행은 (테스트 안에서만) 모두 지워짐
    entry = log(db)
    assert entry.last_status == "success"
    assert entry.last_row_count == 2
    assert entry.last_error is None
    assert entry.last_success_at == entry.last_attempt_at


def test_failure_keeps_rows_and_last_success(db):
    run_collector(API_NAME, JejuCctv, fill(["T1", "T2"]))
    first_success = log(db).last_success_at

    assert run_collector(API_NAME, JejuCctv, fail_with(CollectError("HTTP 500: 서버 오류"))) == 0
    assert codes(db) == ["T1", "T2"]                 # 기존 행 그대로
    entry = log(db)
    assert entry.last_status == "fail"
    assert entry.last_error == "HTTP 500: 서버 오류"
    assert entry.last_success_at == first_success     # 마지막 성공 시각도 그대로
    assert entry.last_row_count == 2
    assert entry.last_attempt_at > first_success


def test_empty_result_keeps_rows(db):
    run_collector(API_NAME, JejuCctv, fill(["T1"]))
    assert run_collector(API_NAME, JejuCctv, fill([])) == 0
    assert codes(db) == ["T1"]
    assert "0건" in log(db).last_error


def test_empty_result_allowed(db):
    """특보·태풍처럼 0건이 정상인 API 는 테이블을 비우고 성공으로 기록."""
    run_collector(API_NAME, JejuCctv, fill(["T1"]))
    assert run_collector(API_NAME, JejuCctv, fill([]), allow_empty=True) == 0
    assert codes(db) == []
    assert log(db).last_status == "success"
    assert log(db).last_row_count == 0


def test_db_error_rolls_back_delete(db):
    """새 행을 넣다가 DB 오류(기본키 중복)가 나면, 앞서 한 "전부 지우기"도 취소돼야 합니다."""
    run_collector(API_NAME, JejuCctv, fill(["T1", "T2"]))
    assert run_collector(API_NAME, JejuCctv, fill(["T3", "T3"])) == 0   # 같은 기본키 두 번 → 오류
    assert codes(db) == ["T1", "T2"]
    assert log(db).last_status == "fail"
    assert "IntegrityError" in log(db).last_error


def test_unexpected_error_message_is_masked(db):
    """CollectError 가 아닌 예상 못 한 오류의 메시지에 키가 섞여 있어도 *** 로 가려 저장."""
    run_collector(API_NAME, JejuCctv, fail_with(ValueError(f"bad url ...serviceKey={FAKE_KEY}")))
    message = log(db).last_error
    assert FAKE_KEY not in message
    assert "***" in message
    assert message.startswith("ValueError:")


def test_real_data_is_untouched_after_tests():
    """(rollback 확인) 이 파일의 테스트가 지운 진짜 CCTV 행과 넣은 pytest_cctv 기록이 DB 에 남아 있지 않아야 함."""
    from app.core.database import SessionLocal
    with SessionLocal() as session:
        assert session.get(CollectLog, API_NAME) is None
        assert session.scalar(select(func.count()).select_from(JejuCctv).where(JejuCctv.cctv_code.like("T_"))) == 0
        assert session.scalar(select(func.count()).select_from(JejuCctv)) > 0  # 진짜 행은 그대로
