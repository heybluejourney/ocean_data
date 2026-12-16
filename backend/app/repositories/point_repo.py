# =============================================================================
# repositories/point_repo.py : 해안 지점 꺼내기 (coast_point)
# -----------------------------------------------------------------------------
# - 대시보드의 지점 카드(애월, 중문, 협재해수욕장 ...)는 coast_point 테이블의 24곳입니다.
#   (제주시 CCTV 19곳 + 해수욕장 5곳. 수집기: collectors/coast_point.py)
# - 주방장은 손님이 고른 지점 이름으로 이 파일의 find_by_name()을 불러
#   좌표(latitude·longitude)와 행정시(city)를 얻고, 그 값으로 다른 창고 직원을 부릅니다.
#     · 좌표 → roms_repo (지점 앞 바다의 수온)
#     · city → forecast_repo (제주시/서귀포시 단기예보 격자의 파고·풍속)
#     · point_id → tide_repo (그 지점의 예측 조위)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 조회 문장을 만들고, 세션으로 실행
# =============================================================================

# --- 외부 라이브러리 ---
from sqlalchemy import select
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.models import CoastPoint


def find_all(db: Session) -> list[CoastPoint]:
    """지점 24곳을 행정시 → 이름 순서로 모두 꺼냅니다. (대시보드 카드 목록용)

    - select(모델) : "SELECT * FROM coast_point" 를 파이썬으로 쓴 것
    - db.scalars(...) : 실행 결과의 각 행을 모델 객체(CoastPoint) 하나로 꺼내 줌
      (db.execute(...)는 행을 튜플처럼 돌려주고, scalars는 첫 칸만 = 객체만 꺼내 줌)
    - .all() : 결과 전체를 리스트로
    """
    stmt = select(CoastPoint).order_by(CoastPoint.city, CoastPoint.name)
    return list(db.scalars(stmt).all())


def find_by_name(db: Session, name: str) -> CoastPoint | None:
    """지점 이름(예: "애월", "협재해수욕장")으로 1곳을 꺼냅니다. 없으면 None.

    - .where(조건) : SQL의 WHERE. 파이썬의 == 를 쓰면 ORM이 SQL의 = 로 바꿔 줍니다.
    - .first() : 첫 줄만. 결과가 없으면 오류 대신 None 을 돌려줍니다.
      (이름은 24곳 모두 다르지만, 혹시 같은 이름이 생겨도 오류가 나지 않게 first 사용)
    """
    stmt = select(CoastPoint).where(CoastPoint.name == name)
    return db.scalars(stmt).first()


def find_by_id(db: Session, point_id: str) -> CoastPoint | None:
    """지점 ID(예: "beach_애월", "cctv_56")로 1곳을 꺼냅니다. 없으면 None.

    - db.get(모델, 기본키값) : 기본키로 1줄 찾기 전용 단축 함수
    """
    return db.get(CoastPoint, point_id)
