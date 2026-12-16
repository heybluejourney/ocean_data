# =============================================================================
# repositories/observation_repo.py : 조위관측소 관측값 꺼내기 (tide_observation)
# -----------------------------------------------------------------------------
# - 제주 조위관측소 5곳(제주·서귀포·성산포·모슬포·추자도)의 "실제로 잰 값"입니다.
#   (예측값인 ROMS·TideBED와 달리 진짜 관측값이라 가장 믿을 만함)
# - 관측소 목록은 collectors/jeju_points.py 의 TIDE_STATIONS 에 있습니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 조회 문장을 만들고, 세션으로 실행
# =============================================================================

# --- 외부 라이브러리 ---
from sqlalchemy import select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import TideObservation


def find_latest(db: Session, obs_code: str) -> TideObservation | None:
    """관측소(예: "DT_0004" 제주)의 가장 최근 관측 1줄을 꺼냅니다. 없으면 None.

    만들어지는 SQL:
        SELECT * FROM tide_observation WHERE obs_code = 'DT_0004'
        ORDER BY observed_at DESC LIMIT 1;

    - .desc() : 내림차순(큰 값 → 작은 값). 시각이면 최근 → 옛날 순서
    - .limit(1) + .first() : 맨 앞 1줄만 가져오기
    - "얼마나 오래된 값인지"(최신 아님 딱지)는 주방장이 observed_at 을 보고 판단합니다.
    """
    stmt = (
        select(TideObservation)
        .where(TideObservation.obs_code == obs_code)
        .order_by(TideObservation.observed_at.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()
