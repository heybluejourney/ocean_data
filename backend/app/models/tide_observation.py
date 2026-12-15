# =============================================================================
# models/tide_observation.py : 조위관측소 오늘 관측값 테이블 (tide_observation)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15155508 해양수산부 국립해양조사원_조위관측소 최신 관측데이터
#     요청 주소: https://apis.data.go.kr/1192136/dtRecent/GetDTRecentApiService
#     응답 1건 예: {"obsvtrNm": "제주", "lot": 126.54305, "lat": 33.5275,
#                  "obsrvnDt": "2026-12-11 00:00", "wndrct": 328.0, "wspd": 5.3,
#                  "maxMmntWspd": 5.3, "artmp": 11.0, "atmpr": 1023.2, "wtem": 18.6,
#                  "bscTdlvHgt": 206.0, "slntQty": 33.9, "crdir": null, "crsp": null}
# - 관측소 1곳 × 관측 시각 1개 = 1행
# - "오늘 0시부터 지금까지"만 둡니다. 수집할 때마다 통째로 교체합니다.
#   → 대시보드에서 "지금 수온"과 "오늘 하루 수온·조위 그래프"를 그릴 때 씁니다.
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


class TideObservation(Base):
    """조위관측소 관측값. 관측소 × 관측 시각 = 1행.

    - 기본키가 열 2개(obs_code, observed_at)입니다. → "복합 기본키"
      같은 관측소라도 시각이 다르면 다른 행이고, 같은 관측소·같은 시각은 1행만 있을 수 있습니다.
    - 측정값은 Float(실수)로 둡니다. 관측 장비가 없거나 고장 나면 비어 있을(NULL) 수 있습니다.
    """

    __tablename__ = "tide_observation"
    __table_args__ = {"comment": "해양조사원 조위관측소 오늘 관측값 (공공데이터포털 15155508)"}

    obs_code: Mapped[str] = mapped_column(
        String(10), primary_key=True, comment="관측소 코드 (예: DT_0004, 요청 파라미터 obsCode)"
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="관측 시각 (API: obsrvnDt)"
    )
    obs_name: Mapped[str] = mapped_column(String(50), comment="관측소 이름 (API: obsvtrNm)")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="위도 (API: lat)")
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="경도 (API: lot)")

    water_temp: Mapped[float | None] = mapped_column(Float, comment="수온 ℃ (API: wtem)")
    air_temp: Mapped[float | None] = mapped_column(Float, comment="기온 ℃ (API: artmp)")
    air_pressure: Mapped[float | None] = mapped_column(Float, comment="기압 hPa (API: atmpr)")
    wind_dir: Mapped[float | None] = mapped_column(Float, comment="풍향 도 (API: wndrct)")
    wind_speed: Mapped[float | None] = mapped_column(Float, comment="풍속 m/s (API: wspd)")
    wind_gust: Mapped[float | None] = mapped_column(Float, comment="최대순간풍속 m/s (API: maxMmntWspd)")
    tide_level: Mapped[float | None] = mapped_column(Float, comment="조위 cm (API: bscTdlvHgt)")
    salinity: Mapped[float | None] = mapped_column(Float, comment="염분 psu (API: slntQty)")
    current_dir: Mapped[float | None] = mapped_column(Float, comment="유향 도 (API: crdir, 관측소에 따라 없음)")
    current_speed: Mapped[float | None] = mapped_column(Float, comment="유속 (API: crsp, 관측소에 따라 없음)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<TideObservation {self.obs_name} {self.observed_at} 수온={self.water_temp}>"
