# =============================================================================
# models/tidebed.py : TideBED 지점별 예측 조위 테이블 (tidebed_prediction)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15156026 해양수산부 국립해양조사원_TideBED 예측 조위(1분)
#     요청 주소: https://apis.data.go.kr/1192136/tidebed/GetTidebedApiService
#     응답 1건 예: {"obsvtrNm": "제주", "lot": 126.54305, "lat": 33.5275,
#                  "slctdDt": "2026-12-11 00:18", "slctdHgt": "202", ... (조화상수 등)}
# - 조위관측소가 없는 해수욕장·해안(애월, 협재, 함덕, 중문)의 조위를 예측한 값입니다.
#   가장 가까운 기준 관측소의 예측에 시간 차·높이 비율을 적용해 계산된 값이 옵니다.
# - 지점 1곳 × 시각 1개 = 1행. "오늘" 하루치(10분 간격)만 두고 수집할 때마다 교체합니다.
# - 응답에는 분조 진폭·지각 같은 조화상수도 있지만, 대시보드에는 필요 없어서 저장하지 않습니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형
from decimal import Decimal  # 오차 없는 소수 (위도·경도)

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Float, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class TidebedPrediction(Base):
    """TideBED 예측 조위. 지점 × 예측 시각 = 1행 (복합 기본키)."""

    __tablename__ = "tidebed_prediction"
    __table_args__ = {"comment": "해양조사원 TideBED 지점별 예측 조위, 오늘 하루 (공공데이터포털 15156026)"}

    point_name: Mapped[str] = mapped_column(
        String(50), primary_key=True, comment="지점 이름 (우리가 정한 이름, 예: 애월)"
    )
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="예측 시각 (API: slctdDt)"
    )
    # 우리가 요청한 좌표 (collectors/jeju_points.py 의 TIDEBED_POINTS)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), comment="요청한 지점 위도 (파라미터 lat)")
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), comment="요청한 지점 경도 (파라미터 lot)")
    tide_level: Mapped[float | None] = mapped_column(Float, comment="지점 예측 조위 cm (API: slctdHgt)")
    # 계산에 쓰인 기준 관측소 (예: 애월 → 제주, 중문 → 화순항)
    ref_station: Mapped[str | None] = mapped_column(String(50), comment="기준 관측소 이름 (API: obsvtrNm)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<TidebedPrediction {self.point_name} {self.predicted_at} {self.tide_level}cm>"
