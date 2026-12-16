# =============================================================================
# repositories/tide_repo.py : 물때(조석) 꺼내기 (tide_forecast, tidebed_prediction)
# -----------------------------------------------------------------------------
# - 테이블이 두 개인 이유
#     tide_forecast      : 조위관측소 5곳의 만조·간조 "시각과 높이" (하루 4번 정도)
#     tidebed_prediction : 해안 지점 24곳(coast_point)의 10분 간격 "예측 조위"
# - 해안 지점 카드에는 tidebed_prediction(그 지점의 지금 물 높이)을,
#   "다음 만조는 몇 시?"에는 가까운 관측소의 tide_forecast 를 씁니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select(), func(SQL 함수 abs·extract)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형 (now 인자)
from decimal import Decimal  # 오차 없는 소수 (coast_point 의 좌표가 이 자료형)

# --- 외부 라이브러리 ---
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import TidebedPrediction, TideForecast


def find_next(
    db: Session, obs_code: str, now: datetime, is_high_tide: bool
) -> TideForecast | None:
    """관측소(obs_code)에서 now 이후 첫 만조(is_high_tide=True) 또는 간조(False) 1줄. 없으면 None.

    만들어지는 SQL (다음 만조 예):
        SELECT * FROM tide_forecast
        WHERE obs_code = 'DT_0004' AND predicted_at >= '지금' AND is_high_tide = true
        ORDER BY predicted_at LIMIT 1;

    - >= : 파이썬 비교 연산자를 그대로 쓰면 ORM이 SQL 조건으로 바꿔 줍니다.
    - .is_(True) : SQL의 "IS TRUE". 참/거짓 열은 == 대신 is_() 로 비교하는 게 SQLAlchemy 관례입니다.
    - order_by(predicted_at) : 오름차순(옛날 → 나중). 그래서 맨 앞이 "지금 이후 가장 먼저 오는 것"
    - 수집한 예보가 now 보다 모두 옛날이면 None 이 나옵니다. (입고가 오래 안 됐다는 뜻)
    """
    stmt = (
        select(TideForecast)
        .where(
            TideForecast.obs_code == obs_code,
            TideForecast.predicted_at >= now,
            TideForecast.is_high_tide.is_(is_high_tide),
        )
        .order_by(TideForecast.predicted_at)
        .limit(1)
    )
    return db.scalars(stmt).first()


def find_nearest_station(
    db: Session, lat: Decimal | float, lon: Decimal | float
) -> TideForecast | None:
    """지점(lat, lon)에서 가장 가까운 조위관측소의 조석예보 1줄을 꺼냅니다. 없으면 None.

    - 관측소 좌표는 tide_forecast 의 latitude·longitude 에 들어 있어서 따로 목록이 필요 없습니다.
    - 돌려받은 행의 obs_code·obs_name 만 쓰면 됩니다. (예: 애월 → DT_0004 제주)
    - 거리 계산은 roms_repo.find_now 와 같은 방식 (위도 차이 + 경도 차이)
    """
    distance = func.abs(TideForecast.latitude - lat) + func.abs(TideForecast.longitude - lon)
    stmt = (
        select(TideForecast)
        .where(TideForecast.latitude.is_not(None))  # 좌표가 빈 행은 거리 계산이 안 되므로 뺌
        .order_by(distance)
        .limit(1)
    )
    return db.scalars(stmt).first()


def find_point_now(db: Session, point_id: str, now: datetime) -> TidebedPrediction | None:
    """해안 지점(point_id, 예: "beach_애월")의 예측 조위 중 now 와 가장 가까운 1줄. 없으면 None.

    - TideBED 는 10분 간격이라, 가장 가까운 시각을 고르면 지금과 최대 5분 차이입니다.
    """
    time_gap = func.abs(func.extract("epoch", TidebedPrediction.predicted_at - now))
    stmt = (
        select(TidebedPrediction)
        .where(TidebedPrediction.point_id == point_id)
        .order_by(time_gap)
        .limit(1)
    )
    return db.scalars(stmt).first()
