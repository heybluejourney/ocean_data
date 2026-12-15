# =============================================================================
# models/lunar_calendar.py : 천문연구원 음양력 테이블 (lunar_calendar)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15012679 한국천문연구원_음양력 정보 (getLunCalInfo)
#     요청 주소: https://apis.data.go.kr/B090041/openapi/service/LrsrCldInfoService/getLunCalInfo
#     응답 1건 예: {"solYear": 2026, "solMonth": 12, "solDay": "01", "solWeek": "화",
#                  "lunYear": 2026, "lunMonth": 10, "lunDay": 23, "lunLeapmonth": "평",
#                  "lunNday": 30, "lunSecha": "병오(丙午)", "lunWolgeon": "기해(己亥)",
#                  "lunIljin": "...", "solJd": 2461376, "solLeapyear": "평"}
# - 양력 날짜 1개 = 1행. 이번 달과 다음 달을 둡니다. (달이 바뀌는 날에도 "내일" 음력이 있게)
#   물때(바닷물 높낮이 주기)는 음력 날짜로 계산하므로, 대시보드에서 음력 날짜를 찾을 때 씁니다.
# - 수집할 때마다 통째로 교체합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import date, datetime

# --- 외부 라이브러리 ---
from sqlalchemy import Boolean, Date, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class LunarCalendar(Base):
    """양력 날짜 1개 = 1행. 기본키는 양력 날짜."""

    __tablename__ = "lunar_calendar"
    __table_args__ = {"comment": "천문연구원 음양력, 이번 달과 다음 달 (공공데이터포털 15012679)"}

    sol_date: Mapped[date] = mapped_column(Date, primary_key=True, comment="양력 날짜 (API: solYear+solMonth+solDay)")
    sol_week: Mapped[str | None] = mapped_column(String(2), comment="요일 (API: solWeek, 예: 화)")
    lun_year: Mapped[int] = mapped_column(Integer, comment="음력 연 (API: lunYear)")
    lun_month: Mapped[int] = mapped_column(Integer, comment="음력 월 (API: lunMonth)")
    lun_day: Mapped[int] = mapped_column(Integer, comment="음력 일 (API: lunDay)")
    is_leap_month: Mapped[bool] = mapped_column(Boolean, comment="윤달이면 True (API: lunLeapmonth 윤/평)")
    lun_month_days: Mapped[int | None] = mapped_column(Integer, comment="그 음력 달의 날수 29 또는 30 (API: lunNday)")
    lun_secha: Mapped[str | None] = mapped_column(String(20), comment="연 간지 (API: lunSecha)")
    lun_wolgeon: Mapped[str | None] = mapped_column(String(20), comment="월 간지 (API: lunWolgeon)")
    lun_iljin: Mapped[str | None] = mapped_column(String(20), comment="일 간지 (API: lunIljin)")
    sol_jd: Mapped[int | None] = mapped_column(Integer, comment="율리우스일 (API: solJd)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        leap = "윤" if self.is_leap_month else ""
        return f"<LunarCalendar 양력 {self.sol_date} = 음력 {leap}{self.lun_month}/{self.lun_day}>"
