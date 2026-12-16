# =============================================================================
# repositories/warning_repo.py : 기상특보·태풍정보 꺼내기 (weather_warning, typhoon_info)
# -----------------------------------------------------------------------------
# - weather_warning 은 "지금 발효 중인 특보 목록"이 아니라 "발표 이력"입니다.
#   제목이 이렇게 들어 있어요. (2026-12-15 실제 데이터)
#       08:00  "... / 풍랑주의보 변경 (*)"
#       10:30  "... / 풍랑주의보 해제 (*)"
#   그래서 "지금 풍랑주의보가 살아 있나?"는 제목을 읽고 해석해야 알 수 있습니다.
#   해석(판단)은 주방장(services)의 일이므로, 창고 직원은 "최근 발표를 최신순으로"만 꺼냅니다.
#   (note/5.repository.md 의 계획에 있던 find_active 를 find_recent 로 바꾼 이유)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 조회 문장을 만들고, 세션으로 실행
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta  # timedelta : 시간 간격 (예: 72시간). 시각에서 빼면 "그만큼 전"

# --- 외부 라이브러리 ---
from sqlalchemy import select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import TyphoonInfo, WeatherWarning


def find_recent(db: Session, now: datetime, hours: int = 72) -> list[WeatherWarning]:
    """now 기준 최근 hours 시간 안에 나온 특보 발표를 최신순으로 모두 꺼냅니다. 없으면 빈 리스트.

    - now - timedelta(hours=72) : 지금부터 72시간(3일) 전 시각
    - 맨 앞(최신) 발표의 제목을 보면 "지금 상태"에 가장 가깝습니다.
    """
    since = now - timedelta(hours=hours)
    stmt = (
        select(WeatherWarning)
        .where(WeatherWarning.issued_at >= since, WeatherWarning.issued_at <= now)
        .order_by(WeatherWarning.issued_at.desc(), WeatherWarning.tm_seq.desc())
    )
    return list(db.scalars(stmt).all())


def find_recent_typhoons(db: Session, now: datetime, hours: int = 72) -> list[TyphoonInfo]:
    """now 기준 최근 hours 시간 안의 태풍정보를 최신순으로 꺼냅니다. 태풍이 없으면 빈 리스트(정상).

    - 태풍정보의 발표 시각(issued_at)은 응답 항목을 아직 확실히 모르는 "예상 항목"이라 비어 있을 수 있습니다.
      그래서 발표 시각 대신 수집 시각(collected_at)으로 최근 것을 고릅니다.
    """
    since = now - timedelta(hours=hours)
    stmt = (
        select(TyphoonInfo)
        .where(TyphoonInfo.collected_at >= since)
        .order_by(TyphoonInfo.collected_at.desc(), TyphoonInfo.id.desc())
    )
    return list(db.scalars(stmt).all())
