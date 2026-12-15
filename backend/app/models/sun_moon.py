# =============================================================================
# models/sun_moon.py : 천문연구원 해·달 출몰 테이블 (sun_moon)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15012688 한국천문연구원_출몰시각 정보 (getAreaRiseSetInfo)
#     요청 주소: https://apis.data.go.kr/B090041/openapi/service/RiseSetInfoService/getAreaRiseSetInfo
#     응답 1건 예: {"location": "제주", "locdate": 20261215, "latitudeNum": "33.5000000",
#                  "longitudeNum": "126.5333330", "sunrise": "0730  ", "suntransit": 122850,
#                  "sunset": "1727  ", "moonrise": "1133  ", "civilm": "0703  ", ...}
#       · 대부분 "HHmm" 뒤에 공백이 붙은 문자열, suntransit 만 HHmmss 숫자로 옵니다.
#       · 달이 뜨지 않는 날은 moonrise 가 비어 있거나 "----" 로 올 수 있습니다 → NULL
# - 지역 × 날짜 = 1행. 오늘 날짜만 둡니다. 수집할 때마다 통째로 교체합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import date, datetime, time  # time : 시각만 (날짜 없음, 예: 07:30)
from decimal import Decimal

# --- 외부 라이브러리 ---
from sqlalchemy import Date, DateTime, Numeric, String, Time
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class SunMoon(Base):
    """해·달 출몰 시각. 지역 × 날짜 = 1행 (복합 기본키)."""

    __tablename__ = "sun_moon"
    __table_args__ = {"comment": "천문연구원 해·달 출몰 시각, 오늘 (공공데이터포털 15012688)"}

    location: Mapped[str] = mapped_column(String(20), primary_key=True, comment="지역 이름 (API: location)")
    loc_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="날짜 (API: locdate)")
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="위도 (API: latitudeNum)")
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="경도 (API: longitudeNum)")

    # Time : 날짜 없이 시각만 저장하는 자료형 (PostgreSQL 의 TIME)
    sunrise: Mapped[time | None] = mapped_column(Time, comment="일출 (API: sunrise)")
    sun_transit: Mapped[time | None] = mapped_column(Time, comment="해 남중 (API: suntransit)")
    sunset: Mapped[time | None] = mapped_column(Time, comment="일몰 (API: sunset)")
    moonrise: Mapped[time | None] = mapped_column(Time, comment="월출 (API: moonrise)")
    moon_transit: Mapped[time | None] = mapped_column(Time, comment="달 남중 (API: moontransit)")
    moonset: Mapped[time | None] = mapped_column(Time, comment="월몰 (API: moonset)")

    # 박명(薄明) : 해가 뜨기 전·진 뒤에도 하늘이 밝은 시간. 해가 지평선 아래 몇 도에 있는지로 나눔
    civil_dawn: Mapped[time | None] = mapped_column(Time, comment="시민박명 아침 (API: civilm)")
    civil_dusk: Mapped[time | None] = mapped_column(Time, comment="시민박명 저녁 (API: civile)")
    nautical_dawn: Mapped[time | None] = mapped_column(Time, comment="항해박명 아침 (API: nautm)")
    nautical_dusk: Mapped[time | None] = mapped_column(Time, comment="항해박명 저녁 (API: naute)")
    astro_dawn: Mapped[time | None] = mapped_column(Time, comment="천문박명 아침 (API: astm)")
    astro_dusk: Mapped[time | None] = mapped_column(Time, comment="천문박명 저녁 (API: aste)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<SunMoon {self.location} {self.loc_date} 일출 {self.sunrise} 일몰 {self.sunset}>"
