# =============================================================================
# models/short_forecast.py : 기상청 단기예보 테이블 (short_forecast)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15084084 기상청_단기예보 조회서비스
#     요청 주소: https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst
#     응답 1건 예: {"baseDate": "20261215", "baseTime": "1100", "category": "TMP",
#                  "fcstDate": "20261215", "fcstTime": "1200", "fcstValue": "11", "nx": 52, "ny": 38}
# - 격자 1곳 × 예보 시각 × 예보 항목(category) = 1행
#   API가 "한 줄에 한 항목"인 세로(long) 형식으로 주므로 그대로 저장합니다.
#   (격자 1곳당 약 835행: 앞으로 3~4일 × 1시간 간격 × 항목 12~14개)
# - 가장 최근 발표 1개만 둡니다. 수집할 때마다 통째로 교체합니다.
#
# category 주요 코드 (data_api_note.md 2장)
#   TMP 기온(℃)  TMN/TMX 최저/최고기온  SKY 하늘상태(1맑음 3구름많음 4흐림)
#   PTY 강수형태(0없음 1비 2비/눈 3눈 4소나기)  POP 강수확률(%)  PCP 1시간 강수량
#   SNO 1시간 신적설  REH 습도(%)  WSD 풍속(m/s)  VEC 풍향(°)  UUU/VVV 동서/남북 바람성분  WAV 파고(m)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class ShortForecast(Base):
    """단기예보 값 1개. 격자(nx, ny) × 예보 시각 × 항목 = 1행 (복합 기본키)."""

    __tablename__ = "short_forecast"
    __table_args__ = {"comment": "기상청 단기예보, 최근 발표 1개 (공공데이터포털 15084084)"}

    nx: Mapped[int] = mapped_column(Integer, primary_key=True, comment="예보 격자 X (API: nx)")
    ny: Mapped[int] = mapped_column(Integer, primary_key=True, comment="예보 격자 Y (API: ny)")
    forecast_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, comment="예보 대상 시각 (API: fcstDate + fcstTime)"
    )
    category: Mapped[str] = mapped_column(
        String(10), primary_key=True, comment="예보 항목 코드 (API: category, 예: TMP 기온)"
    )
    area_name: Mapped[str] = mapped_column(String(20), comment="격자 이름 (예: 제주시, 서귀포시)")

    # 값은 원본 문자열과 숫자를 함께 둡니다.
    #   PCP(강수량)는 "강수없음", "1mm 미만"처럼 글자로 오는 경우가 있어서 숫자로만 저장할 수 없습니다.
    fcst_value: Mapped[str] = mapped_column(String(20), comment="예보 값 원본 문자열 (API: fcstValue)")
    #   value_num 규칙: "강수없음"·"적설없음" → 0, "1.0mm" → 1.0, "1mm 미만" → NULL
    value_num: Mapped[float | None] = mapped_column(
        Float, comment="예보 값을 숫자로 바꾼 것 (강수없음=0, 1.0mm=1.0, '1mm 미만'은 NULL)"
    )

    base_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="발표 시각 (API: baseDate + baseTime)"
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<ShortForecast {self.area_name} {self.forecast_at} {self.category}={self.fcst_value}>"
