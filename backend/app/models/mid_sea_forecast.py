# =============================================================================
# models/mid_sea_forecast.py : 기상청 중기해상예보 테이블 (mid_sea_forecast)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15059468 기상청_중기예보 조회서비스 (getMidSeaFcst)
#     요청 주소: https://apis.data.go.kr/1360000/MidFcstInfoService/getMidSeaFcst
#     응답 1건 예 (해역 1곳당 1건, 날짜가 열 이름에 들어 있는 가로 형식):
#       {"regId": "12B10500", "wf5Am": "흐리고 비", "wf5Pm": ..., "wf8": "구름많음", ...,
#        "wh5AAm": 0.5, "wh5BAm": 2.0, ..., "wh10A": 0.5, "wh10B": 3.0}
#       · wf = 날씨, wh = 파고(m), A = 최저 / B = 최고
#       · 5~7일 뒤는 오전(Am)·오후(Pm)로, 8~10일 뒤는 하루 하나로 옵니다.
# - 저장할 때는 세로(long) 형식으로 바꿉니다: 해역 × 날짜 × 시간대(오전·오후·하루) = 1행
#   → 화면에서 "날짜별로 줄 세우기"가 쉬워지고, 열이 30개 가까이 되는 것을 막습니다.
# - 가장 최근 발표 1개만 둡니다. 수집할 때마다 통째로 교체합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import date, datetime  # date : 날짜만 (시각 없음)

# --- 외부 라이브러리 ---
from sqlalchemy import Date, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class MidSeaForecast(Base):
    """중기해상예보. 해역 × 날짜 × 시간대 = 1행 (복합 기본키)."""

    __tablename__ = "mid_sea_forecast"
    __table_args__ = {"comment": "기상청 중기해상예보 5~10일 뒤, 최근 발표 1개 (공공데이터포털 15059468)"}

    reg_id: Mapped[str] = mapped_column(String(10), primary_key=True, comment="해역 코드 (API: regId)")
    forecast_date: Mapped[date] = mapped_column(
        Date, primary_key=True, comment="예보 대상 날짜 (발표일 + N일, API 열 이름의 숫자)"
    )
    # period : "am"(오전), "pm"(오후), "day"(하루 전체, 8~10일 뒤)
    period: Mapped[str] = mapped_column(String(3), primary_key=True, comment="시간대: am 오전, pm 오후, day 하루")
    reg_name: Mapped[str] = mapped_column(String(30), comment="해역 이름 (예: 제주도 해상)")
    days_after: Mapped[int] = mapped_column(comment="발표일로부터 며칠 뒤인지 (5~10)")
    weather: Mapped[str | None] = mapped_column(String(30), comment="날씨 (API: wf5Am 등)")
    wave_min: Mapped[float | None] = mapped_column(Float, comment="최저 파고 m (API: wh5AAm 등의 A)")
    wave_max: Mapped[float | None] = mapped_column(Float, comment="최고 파고 m (API: wh5BAm 등의 B)")

    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="발표 시각 (요청 파라미터 tmFc, 06시·18시)"
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<MidSeaForecast {self.reg_name} {self.forecast_date} {self.period} {self.weather}>"
