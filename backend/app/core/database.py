# =============================================================================
# core/database.py : DB(PostgreSQL) 연결과 세션 만들기
# -----------------------------------------------------------------------------
# - 식당으로 치면 "창고 출입문"입니다.
#   입고 담당(collectors), 창고 직원(repositories), 선반 배치도(models)가
#   모두 이 파일을 통해 창고(ocean_data DB)에 들어갑니다.
# - 이 파일이 만드는 것 4가지
#     1) engine       : DB와 연결을 맺고 관리하는 객체 (출입문 그 자체)
#     2) SessionLocal : 세션(DB 작업 한 묶음)을 찍어 내는 공장
#     3) Base         : 모든 ORM 모델(테이블 클래스)의 부모 클래스
#     4) get_db()     : FastAPI 라우터에서 세션을 빌려 쓰고 자동으로 돌려주는 함수
# - 다른 파일에서는 이렇게 씁니다.
#       from app.core.database import Base, SessionLocal, get_db
#
# [외부 라이브러리] 설치: pip install sqlalchemy "psycopg[binary]"
#   - SQLAlchemy     2.1.10 : 파이썬 코드로 DB를 다루는 ORM(통역기). engine·세션·모델을 제공
#   - psycopg        3.3.10 : 파이썬이 PostgreSQL에 접속하는 드라이버 (import 하지는 않음)
#   - psycopg-binary 3.3.10 : psycopg를 컴파일 없이 쓰게 해 주는 설치판 ([binary] 옵션)
#   - (함께 설치됨) tzdata 2026.6 : 시간대 정보. 윈도우에서 psycopg가 사용
#   ※ SQLAlchemy가 psycopg를 쓰게 하려면 .env의 DATABASE_URL이
#     "postgresql+psycopg://" 로 시작해야 합니다. ("postgresql://" 이면 psycopg2를 찾다가 오류)
# =============================================================================

# --- 기본 내장 모듈 ---
from collections.abc import Generator  # "값을 하나씩 내주는 함수"의 자료형 표시용 (get_db에 사용)

# --- 외부 라이브러리 ---
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings  # .env 값을 모아 둔 설정 객체


# -----------------------------------------------------------------------------
# 1) engine : DB 출입문
# -----------------------------------------------------------------------------
# create_engine(접속주소, 옵션...)
#   - 이 줄이 실행될 때 바로 DB에 접속하지는 않습니다.
#     실제로 쿼리를 보낼 때 처음 접속합니다. (그래서 DB가 꺼져 있어도 서버는 켜짐)
#   - 한 번 맺은 연결은 버리지 않고 "연결 풀(pool)"에 모아 두었다가 재사용합니다.
#     매번 새로 접속하면 느리기 때문입니다.
#   - pool_pre_ping=True : 풀에 있던 연결을 꺼내 쓰기 전에 살아 있는지 먼저 확인합니다.
#     DB를 재시작했거나 오래 쉬어서 끊긴 연결로 쿼리를 보내다 오류 나는 것을 막아 줍니다.
#   - echo=False : True로 바꾸면 실행되는 SQL을 터미널에 모두 출력합니다. (디버깅할 때 유용)
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    echo=False,
)


# -----------------------------------------------------------------------------
# 2) SessionLocal : 세션 공장
# -----------------------------------------------------------------------------
# 세션(Session) = DB 작업 한 묶음. "넣고, 고치고, 지우고"를 모았다가
#                 commit() 하면 한꺼번에 반영, rollback() 하면 한꺼번에 취소합니다.
#                 → collectors의 "성공했을 때만 교체" 규칙이 이 기능으로 동작합니다.
# sessionmaker(...) 는 세션을 만드는 "틀"이고, SessionLocal() 처럼 호출하면 세션이 하나 생깁니다.
#   - bind=engine       : 이 공장이 만드는 세션은 위의 engine(출입문)을 씁니다.
#   - autoflush=False   : 쿼리를 보낼 때마다 변경 사항을 DB로 자동으로 밀어 넣지 않습니다.
#                         언제 반영되는지 직접 정할 수 있어서 학습할 때 헷갈림이 적습니다.
#   - expire_on_commit=False : commit 뒤에도 객체의 값을 그대로 읽을 수 있게 합니다.
#                         (기본값 True면 commit 뒤 값을 읽을 때 DB를 다시 조회함)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


# -----------------------------------------------------------------------------
# 3) Base : 모든 ORM 모델의 부모 클래스 (선반 배치도의 공통 양식)
# -----------------------------------------------------------------------------
# models/ 폴더의 테이블 클래스는 모두 이 Base를 상속합니다.
#     class TideObservation(Base):
#         __tablename__ = "tide_observation"
#         ...
# 상속한 클래스는 자동으로 Base.metadata(테이블 목록표)에 등록됩니다.
# 나중에 Base.metadata.create_all(engine) 처럼 목록표를 보고 테이블을 만들 수도 있습니다.
class Base(DeclarativeBase):
    """모든 ORM 모델이 상속하는 부모 클래스. 내용은 비워 둬도 됩니다."""

    pass


# -----------------------------------------------------------------------------
# 4) get_db() : FastAPI에서 세션 빌려 쓰기
# -----------------------------------------------------------------------------
def get_db() -> Generator[Session, None, None]:
    """요청 하나가 처리되는 동안 쓸 세션을 빌려주고, 끝나면 반드시 돌려받습니다.

    라우터에서 이렇게 씁니다. (Depends: FastAPI가 이 함수를 대신 호출해 결과를 넣어 줌)
        from fastapi import Depends
        from sqlalchemy.orm import Session
        from app.core.database import get_db

        @router.get("/api/...")
        def read_something(db: Session = Depends(get_db)):
            ...

    - yield : 세션을 "잠깐 빌려주고" 이 자리에서 멈춥니다.
              요청 처리가 끝나면 멈췄던 곳부터 다시 실행되어 finally로 갑니다.
    - finally : 오류가 나든 안 나든 항상 실행됩니다. 그래서 세션이 꼭 닫힙니다.
                (닫지 않으면 연결이 풀로 돌아가지 않아 결국 연결이 모자라게 됨)
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# -----------------------------------------------------------------------------
# 접속 확인용 함수
# -----------------------------------------------------------------------------
def check_connection() -> dict:
    """DB에 실제로 접속해서 어느 DB에 어떤 계정으로 들어왔는지 돌려줍니다.

    - 비밀번호는 돌려주지 않습니다.
    - text("SQL") : SQL 문장을 직접 쓸 때 SQLAlchemy에 "이건 SQL 문자열이다"라고 알려 주는 포장지
    - with engine.connect() as conn : 연결을 하나 빌려 쓰고, with 블록이 끝나면 자동으로 돌려줍니다.
    """
    with engine.connect() as conn:
        row = conn.execute(
            text("select current_database(), current_user, version()")
        ).one()  # .one() : 결과가 정확히 1행일 때 그 행을 꺼냄
    return {
        "database": row[0],
        "user": row[1],
        "server": row[2].split(",")[0],  # "PostgreSQL 19.x on ..." 에서 앞부분만
    }


# 이 파일을 직접 실행하면 접속을 확인합니다.
#   실행: (backend 폴더에서) python -m app.core.database
#   - python -m 모듈경로 : 파일 경로 대신 "모듈 이름"으로 실행. 그래야 from app... import가 동작함
#   - if __name__ == "__main__" : 직접 실행할 때만 아래가 돌고, 다른 파일이 import할 때는 안 돎
if __name__ == "__main__":
    print(check_connection())
