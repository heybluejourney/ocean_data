# =============================================================================
# repositories/log_repo.py : 입고 장부 꺼내기 (collect_log)
# -----------------------------------------------------------------------------
# - collect_log 는 API 하나당 1줄로 "마지막으로 언제 사 왔고, 성공했는지"를 적어 둔 장부입니다.
# - 주방장은 last_success_at 을 보고 "이 재료는 최신이 아님" 딱지를 붙입니다.
#   (예: 관측값이 3시간 넘게 갱신되지 않았으면 화면에 "최신 아님" 표시)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 조회 문장을 만들고, 세션으로 실행
# =============================================================================

# --- 외부 라이브러리 ---
from sqlalchemy import select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import CollectLog


def find_all(db: Session) -> list[CollectLog]:
    """API별 수집 기록을 이름순으로 모두 꺼냅니다. (화면 하단 "마지막 갱신 시각" 목록용)"""
    stmt = select(CollectLog).order_by(CollectLog.api_name)
    return list(db.scalars(stmt).all())


def find_one(db: Session, api_name: str) -> CollectLog | None:
    """API 하나(예: "roms_forecast")의 수집 기록을 꺼냅니다. 아직 한 번도 수집 안 했으면 None.

    - api_name 이 기본키라서 db.get(모델, 기본키값) 으로 바로 찾습니다.
    """
    return db.get(CollectLog, api_name)
