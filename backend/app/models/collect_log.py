# =============================================================================
# models/collect_log.py : 수집 기록 테이블 (collect_log)
# -----------------------------------------------------------------------------
# - 식당으로 치면 "입고 일지"입니다.
#   시장(공공 API)마다 언제 마지막으로 사러 갔는지, 성공했는지, 실패했다면 왜인지 적어 둡니다.
# - API 하나 = 1행. 수집할 때마다 새 행을 쌓지 않고, 그 API의 행을 덮어씁니다.
#   (대시보드는 "지금 상태"만 보여 주므로, 마지막 기록만 있으면 됩니다)
# - 쓰는 곳
#   1) 대시보드: "CCTV 목록은 2026-12-11 14:00에 받은 데이터입니다" 처럼 수집 시각 표시
#   2) 수집기: 서버를 다시 켰을 때 수집 간격이 아직 안 지난 API는 건너뛰어 호출 한도를 아낌
#              (예: 1시간 전에 성공한 CCTV 목록은 다시 받지 않음)
#   3) 문제 찾기: 실패했다면 last_error에 오류 메시지가 남음 (예: "HTTP 429 LIMITED")
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형

# --- 외부 라이브러리 ---
from sqlalchemy import CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base  # 모든 모델의 부모 클래스


class CollectLog(Base):
    """수집 대상 API 하나 = 1행. 그 API의 마지막 수집 결과를 담습니다."""

    __tablename__ = "collect_log"
    __table_args__ = (
        # CheckConstraint : 열에 들어갈 수 있는 값을 DB가 직접 검사하게 하는 규칙
        #   last_status에는 'success' 또는 'fail'만 들어갈 수 있습니다. (오타 방지)
        CheckConstraint(
            "last_status IN ('success', 'fail')", name="ck_collect_log_status"
        ),
        {"comment": "API별 마지막 수집 결과 (입고 일지)"},
    )

    # 수집 대상 이름. 수집기마다 정해 둔 고정 이름을 씁니다. (예: "jeju_cctv")
    #   보통 그 API의 데이터가 들어가는 테이블 이름과 같게 맞춥니다.
    api_name: Mapped[str] = mapped_column(
        String(50), primary_key=True, comment="수집 대상 이름 (예: jeju_cctv)"
    )

    # 마지막으로 수집을 시도한 시각 (성공이든 실패든)
    last_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="마지막 시도 시각"
    )

    # 마지막 시도의 결과: 'success' 또는 'fail'
    last_status: Mapped[str] = mapped_column(
        String(10), comment="마지막 시도 결과 (success/fail)"
    )

    # 마지막으로 "성공"한 시각. 한 번도 성공하지 못했다면 비어 있음(NULL)
    #   실패해도 이 값은 그대로 둡니다. → "지금 보이는 데이터는 언제 받은 것인지"를 알려 주는 값
    last_success_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="마지막 성공 시각 (실패해도 유지)"
    )

    # 마지막으로 성공했을 때 저장한 행 수 (예: CCTV 19)
    last_row_count: Mapped[int | None] = mapped_column(
        Integer, comment="마지막 성공 때 저장한 행 수"
    )

    # 마지막 시도가 실패했을 때의 오류 메시지. 성공하면 비움(NULL)
    #   Text : 길이 제한이 없는 문자열 (오류 메시지는 길이를 예상하기 어려워서)
    last_error: Mapped[str | None] = mapped_column(
        Text, comment="마지막 실패의 오류 메시지 (성공하면 비움)"
    )

    def __repr__(self) -> str:
        """print(객체) 했을 때 보기 좋게 보여 주는 문자열 (디버깅용)"""
        return f"<CollectLog {self.api_name} {self.last_status} {self.last_attempt_at}>"
