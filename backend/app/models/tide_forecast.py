# =============================================================================
# models/tide_forecast.py : 조석예보(만조·간조) 테이블 (tide_forecast)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15156018 해양수산부 국립해양조사원_조석예보(고, 저조)
#     요청 주소: https://apis.data.go.kr/1192136/tideFcstHghLw/GetTideFcstHghLwApiService
#     응답 1건 예: {"obsvtrNm": "제주", "lot": 126.54305, "lat": 33.5275,
#                  "predcDt": "2026-12-12 12:52", "predcTdlvVl": 253.0, "extrSe": "3"}
# - 관측소 1곳 × 만조·간조 시각 1개 = 1행 (하루에 보통 4건)
# - "오늘과 내일" 예보만 둡니다. 수집할 때마다 통째로 교체합니다.
#   내일까지 받는 이유: 밤에 대시보드를 보면 "다음 만조"가 내일 새벽일 수 있어서.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형
from decimal import Decimal  # 오차 없는 소수 (위도·경도)

# --- 외부 라이브러리 ---
from sqlalchemy import Boolean, DateTime, Float, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class TideForecast(Base):
    """만조·간조 예보. 관측소 × 예측 시각 = 1행 (복합 기본키)."""

    __tablename__ = "tide_forecast"
    __table_args__ = {"comment": "해양조사원 조석예보 만조·간조, 오늘과 내일 (공공데이터포털 15156018)"}

    obs_code: Mapped[str] = mapped_column(
        String(10), primary_key=True, comment="관측소 코드 (예: DT_0004)"
    )
    predicted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="만조·간조 예측 시각 (API: predcDt)"
    )
    obs_name: Mapped[str] = mapped_column(String(50), comment="관측소 이름 (API: obsvtrNm)")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="위도 (API: lat)")
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="경도 (API: lot)")
    tide_level: Mapped[float | None] = mapped_column(Float, comment="예측 조위 cm (API: predcTdlvVl)")

    # API의 extrSe 코드("1"~"4")를 그대로 저장합니다.
    extreme_code: Mapped[str | None] = mapped_column(String(5), comment="고·저조 구분 코드 원본 (API: extrSe)")
    # 만조(고조)면 True, 간조(저조)면 False
    #   2026-12-11~12 응답을 비교해서 정한 규칙: 1·3 = 고조, 2·4 = 저조
    #   (예: 12/12 06:17 49cm "2", 12:52 253cm "3", 19:24 108cm "4")
    #   ※ 공식 문서로 확인한 규칙이 아니라서 원본 코드(extreme_code)도 함께 둡니다.
    is_high_tide: Mapped[bool | None] = mapped_column(
        Boolean, comment="만조(고조)면 True, 간조(저조)면 False (extrSe 1·3=고조, 2·4=저조로 추정)"
    )

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        kind = "만조" if self.is_high_tide else "간조"
        return f"<TideForecast {self.obs_name} {self.predicted_at} {kind} {self.tide_level}cm>"
