# =============================================================================
# repositories/forecast_repo.py : 기상청 단기예보 꺼내기 (short_forecast)
# -----------------------------------------------------------------------------
# - 단기예보는 격자 2곳(제주시, 서귀포시) × 1시간 간격 예보 시각 × 항목 코드로 저장되어 있습니다.
#   지점의 행정시(coast_point.city)가 곧 격자 이름(area_name)입니다.
# - 대시보드에서 주로 쓰는 항목 코드
#     WAV 파고(m) · WSD 풍속(m/s) · VEC 풍향(도) · TMP 기온(℃)
#     SKY 하늘상태(1 맑음, 3 구름많음, 4 흐림) · PTY 강수형태(0 없음, 1 비 ...) · POP 강수확률(%)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select(), func(SQL 함수 abs·extract)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형 (now 인자)

# --- 외부 라이브러리 ---
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import ShortForecast

# 지점 현황 카드에 기본으로 꺼낼 항목들
DEFAULT_CATEGORIES = ("WAV", "WSD", "VEC", "TMP", "SKY", "PTY", "POP")


def find_now(db: Session, area_name: str, category: str, now: datetime) -> ShortForecast | None:
    """격자(area_name, 예: "제주시")의 항목(category, 예: "WAV")에서
    예보 시각이 now 와 가장 가까운 1줄을 꺼냅니다. 없으면 None.

    - 숫자 값은 row.value_num, 원본 글자는 row.fcst_value 에 있습니다.
      (강수량처럼 "1mm 미만"이 오는 항목은 value_num 이 비어 있을 수 있음)
    - 시각 차이를 고르는 방법은 roms_repo.find_now 와 같습니다.
    """
    time_gap = func.abs(func.extract("epoch", ShortForecast.forecast_at - now))
    stmt = (
        select(ShortForecast)
        .where(ShortForecast.area_name == area_name, ShortForecast.category == category)
        .order_by(time_gap)
        .limit(1)
    )
    # where(조건1, 조건2) : 쉼표로 여러 조건을 주면 AND(그리고)로 묶입니다.
    return db.scalars(stmt).first()


def find_now_many(
    db: Session,
    area_name: str,
    now: datetime,
    categories: tuple[str, ...] = DEFAULT_CATEGORIES,
) -> dict[str, ShortForecast]:
    """여러 항목을 한 번에 꺼내서 {항목코드: 행} 딕셔너리로 돌려줍니다.

    예) find_now_many(db, "제주시", now)["WAV"].value_num → 지금 제주시 파고

    - 항목마다 find_now 를 부릅니다. (항목 7개 = 쿼리 7번, 테이블이 작아서 충분히 빠름)
    - 값이 없는 항목은 딕셔너리에서 빠집니다. → 쓰는 쪽에서 .get("WAV") 로 꺼내면 None 처리 가능
    - {키: 값 for ...} : "딕셔너리 컴프리헨션". 반복하면서 딕셔너리를 한 줄로 만드는 문법
    """
    rows = {category: find_now(db, area_name, category, now) for category in categories}
    return {category: row for category, row in rows.items() if row is not None}
