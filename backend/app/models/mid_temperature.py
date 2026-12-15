# =============================================================================
# models/mid_temperature.py : 기상청 중기기온예보 테이블 (mid_temperature)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15059468 기상청_중기예보 조회서비스 (getMidTa)
#     요청 주소: https://apis.data.go.kr/1360000/MidFcstInfoService/getMidTa
#     응답 1건 예 (지역 1곳당 1건, 가로 형식):
#       {"regId": "11G00201", "taMin5": 7, "taMin5Low": 5, "taMin5High": 8,
#        "taMax5": 10, "taMax5Low": 8, "taMax5High": 11, ... "taMax10High": 14}
#       · taMin/taMax = 최저/최고기온, Low/High = 예상 범위의 하한/상한
# - 저장할 때는 세로 형식으로 바꿉니다: 지역 × 날짜 = 1행
# - 가장 최근 발표 1개만 둡니다. 수집할 때마다 통째로 교체합니다.
#
# ※ 2026-12-15 응답에서 8~10일 뒤의 Low 값이 모두 0 이었습니다 (예: taMin8=6, taMin8Low=0).
#   "범위 하한을 주지 않음"이라는 뜻으로 보이지만 공식 문서로 확인하지 못해서, 받은 값 그대로 저장합니다.
#   화면에 범위를 그릴 때는 이 점을 주의합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import date, datetime

# --- 외부 라이브러리 ---
from sqlalchemy import Date, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class MidTemperature(Base):
    """중기기온예보. 지역 × 날짜 = 1행 (복합 기본키)."""

    __tablename__ = "mid_temperature"
    __table_args__ = {"comment": "기상청 중기기온예보 5~10일 뒤, 최근 발표 1개 (공공데이터포털 15059468)"}

    reg_id: Mapped[str] = mapped_column(String(10), primary_key=True, comment="지역 코드 (API: regId)")
    forecast_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="예보 대상 날짜 (발표일 + N일)")
    reg_name: Mapped[str] = mapped_column(String(30), comment="지역 이름 (예: 제주, 서귀포)")
    days_after: Mapped[int] = mapped_column(comment="발표일로부터 며칠 뒤인지 (5~10)")

    ta_min: Mapped[float | None] = mapped_column(Float, comment="최저기온 ℃ (API: taMinN)")
    ta_min_low: Mapped[float | None] = mapped_column(Float, comment="최저기온 범위 하한 (API: taMinNLow)")
    ta_min_high: Mapped[float | None] = mapped_column(Float, comment="최저기온 범위 상한 (API: taMinNHigh)")
    ta_max: Mapped[float | None] = mapped_column(Float, comment="최고기온 ℃ (API: taMaxN)")
    ta_max_low: Mapped[float | None] = mapped_column(Float, comment="최고기온 범위 하한 (API: taMaxNLow)")
    ta_max_high: Mapped[float | None] = mapped_column(Float, comment="최고기온 범위 상한 (API: taMaxNHigh)")

    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="발표 시각 (요청 파라미터 tmFc, 06시·18시)"
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<MidTemperature {self.reg_name} {self.forecast_date} {self.ta_min}~{self.ta_max}℃>"
