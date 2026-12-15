# =============================================================================
# models/weather_warning.py : 기상청 기상특보 목록 테이블 (weather_warning)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15000415 기상청_기상특보 조회서비스 (getWthrWrnList)
#     요청 주소: https://apis.data.go.kr/1360000/WthrWrnInfoService/getWthrWrnList
#     응답 1건 예: {"stnId": "184", "title": "[특보] 제12-36호 : 2026.12.15.10:30 / 풍랑주의보 해제 (*)",
#                  "tmFc": 202612151030, "tmSeq": 36}
# - 발표 1건 = 1행. 제주지방기상청(184)이 최근 7일 동안 발표한 목록을 둡니다.
#   제목(title)에 "풍랑주의보 발표/해제" 같은 내용이 들어 있어서, 화면에는 최신 발표부터 보여 줍니다.
# - 특보가 하나도 없으면 0행이 정상입니다. (수집기에서 allow_empty=True)
# - 수집할 때마다 통째로 교체합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class WeatherWarning(Base):
    """기상특보 발표 1건. 관서 × 발표 시각 × 발표 번호 = 1행 (복합 기본키)."""

    __tablename__ = "weather_warning"
    __table_args__ = {"comment": "기상청 기상특보 목록, 제주지방기상청 최근 7일 (공공데이터포털 15000415)"}

    stn_id: Mapped[str] = mapped_column(String(5), primary_key=True, comment="발표 관서 번호 (API: stnId, 184 제주)")
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="발표 시각 (API: tmFc)"
    )
    tm_seq: Mapped[int] = mapped_column(Integer, primary_key=True, comment="발표 번호 (API: tmSeq)")
    title: Mapped[str] = mapped_column(String(200), comment="특보 제목 (API: title)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<WeatherWarning {self.issued_at} {self.title}>"
