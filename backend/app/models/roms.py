# =============================================================================
# models/roms.py : ROMS 수치예측모델 테이블 (roms_forecast)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15142227 해양수산부 국립해양조사원_ROMS 수치예측모델 조회
#     요청 주소: https://apis.data.go.kr/1192136/roms/GetRomsApiService
#     응답 1건 예: {"predcDt": "2026-12-11 00:00:00", "lat": 34.92295, "lot": 129.02008,
#                  "crdir": 66.73, "crsp": 0.34, "wtem": 17.05}
# - 바다를 바둑판(격자)으로 나눠 컴퓨터로 계산한 "예측" 수온·해류입니다. (관측값이 아님)
#   조위관측소가 없는 곳(애월, 협재 등)의 수온은 가장 가까운 격자점 값으로 보여 줍니다.
# - 격자점 1개 × 예측 시각 1개 = 1행. 제주 범위 전체가 약 5만 행입니다.
# - 수집할 때마다 통째로 교체합니다. (오늘 00시부터 약 7일 뒤까지의 최신 예측)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형
from decimal import Decimal  # 오차 없는 소수 (위도·경도)

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Float, Index, Numeric
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class RomsForecast(Base):
    """ROMS 예측값. 예측 시각 × 위도 × 경도 = 1행 (기본키가 열 3개인 복합 기본키)."""

    __tablename__ = "roms_forecast"
    __table_args__ = (
        # Index : 책의 "찾아보기"처럼 특정 열로 빨리 찾게 해 주는 장치
        #   대시보드는 "특정 지점(위도·경도)의 시간별 예측"을 자주 찾으므로 위도·경도 순서 인덱스를 둡니다.
        #   (기본키 인덱스는 예측 시각이 앞이라 "특정 시각의 전체 지도"를 찾을 때 빠름)
        Index("ix_roms_forecast_point", "latitude", "longitude"),
        {"comment": "해양조사원 ROMS 수치예측 수온·해류, 제주 범위 (공공데이터포털 15142227)"},
    )

    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="예측 시각 (API: predcDt)"
    )
    latitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6), primary_key=True, comment="격자점 위도 (API: lat)"
    )
    longitude: Mapped[Decimal] = mapped_column(
        Numeric(9, 6), primary_key=True, comment="격자점 경도 (API: lot)"
    )
    water_temp: Mapped[float | None] = mapped_column(Float, comment="예측 수온 ℃ (API: wtem)")
    current_dir: Mapped[float | None] = mapped_column(Float, comment="예측 유향 도 (API: crdir)")
    current_speed: Mapped[float | None] = mapped_column(Float, comment="예측 유속 m/s (API: crsp)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<RomsForecast {self.predicted_at} ({self.latitude}, {self.longitude}) 수온={self.water_temp}>"
