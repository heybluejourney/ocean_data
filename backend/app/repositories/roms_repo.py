# =============================================================================
# repositories/roms_repo.py : ROMS 예측 수온·유속 꺼내기 (roms_forecast)
# -----------------------------------------------------------------------------
# - ROMS는 바다를 격자(바둑판)로 나눠 시각별 수온·유속을 예측한 값입니다.
#   수집기는 지점마다 주변 작은 사각형의 격자만 받아 둡니다. (collectors/roms.py)
# - 지점 좌표와 딱 맞는 격자는 없으므로 "가장 가까운 격자"의 "지금과 가장 가까운 시각"을 꺼냅니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select(), func(SQL 함수 abs·extract 를 파이썬에서 쓰기)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형 (now 인자)
from decimal import Decimal  # 오차 없는 소수 (coast_point 의 좌표가 이 자료형)

# --- 외부 라이브러리 ---
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import RomsForecast


def find_now(
    db: Session, lat: Decimal | float, lon: Decimal | float, now: datetime
) -> RomsForecast | None:
    """지점(lat, lon)에서 가장 가까운 격자의, now 와 가장 가까운 예측 1줄을 꺼냅니다. 없으면 None.

    만들어지는 SQL (애월 예):
        SELECT * FROM roms_forecast
        ORDER BY abs(latitude - 33.468) + abs(longitude - 126.309),        -- 1순위: 가까운 격자
                 abs(extract(epoch FROM predicted_at - '2026-12-16 14:00+09')) -- 2순위: 가까운 시각
        LIMIT 1;

    - func.xxx(...) : SQL 함수를 파이썬에서 부르는 방법. func.abs → SQL의 abs()
    - 거리 = 위도 차이 + 경도 차이 (정확한 거리 공식은 아니지만, 격자 몇 개 중 가장 가까운 것을 고르기엔 충분)
    - extract("epoch", 시각차) : 시각 차이(interval)를 "초"라는 숫자로 바꿈 → abs 로 크기만 비교
    - order_by 에 두 개를 주면, 1순위가 같을 때 2순위로 순서를 정합니다.
      → 같은 격자(거리 같음) 안에서 지금과 가장 가까운 시각이 맨 앞에 옵니다.
    """
    distance = func.abs(RomsForecast.latitude - lat) + func.abs(RomsForecast.longitude - lon)
    time_gap = func.abs(func.extract("epoch", RomsForecast.predicted_at - now))
    stmt = select(RomsForecast).order_by(distance, time_gap).limit(1)
    return db.scalars(stmt).first()
