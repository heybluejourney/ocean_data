# =============================================================================
# core/init_db.py : models/ 에 정의한 테이블을 DB에 만들기
# -----------------------------------------------------------------------------
# - 식당으로 치면 "선반 배치도(models)를 보고 창고에 실제 선반을 설치하는 일"입니다.
# - 실행: (backend 폴더에서) python -m app.core.init_db
# - 하는 일
#   1) Base.metadata.create_all : 아직 없는 테이블만 만듭니다.
#      이미 있는 테이블은 건드리지 않습니다. (데이터도 그대로, 열을 바꿔도 반영 안 됨)
#      → 열 구조를 바꾸려면 테이블을 지우고 다시 만들거나 ALTER TABLE을 직접 실행해야 합니다.
#   2) 만든 테이블의 CREATE TABLE SQL을 database/schema.sql 에 저장합니다.
#      모델이 실제로 어떤 SQL이 되는지 눈으로 확인하고, ERD를 그릴 때 참고하려고.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : create_all(테이블 만들기), CreateTable(SQL 문장 만들기)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 파일에 생성 시각을 적으려고
from pathlib import Path  # 파일 경로 다루기

# --- 외부 라이브러리 ---
from sqlalchemy import inspect
from sqlalchemy.schema import CreateTable

# --- 우리 프로젝트 모듈 ---
from app import models  # noqa: F401  ← import만 해도 모든 모델이 Base.metadata에 등록됨
from app.core.config import ROOT  # 프로젝트 맨 위 폴더
from app.core.database import Base, engine

# CREATE TABLE SQL을 저장할 파일 (프로젝트 맨 위의 database/ 폴더)
SCHEMA_FILE = ROOT / "database" / "schema.sql"


def create_tables() -> list[str]:
    """아직 없는 테이블을 만들고, 지금 DB에 있는 테이블 이름 목록을 돌려줍니다."""
    # checkfirst=True(기본값) : 테이블이 이미 있는지 먼저 확인하고 없을 때만 CREATE
    Base.metadata.create_all(engine)
    # inspect(engine) : DB에 실제로 무엇이 있는지 들여다보는 도구
    return inspect(engine).get_table_names()


def write_schema_sql(path: Path = SCHEMA_FILE) -> None:
    """모델을 CREATE TABLE SQL 문장으로 바꿔 파일에 저장합니다. (DB는 바꾸지 않음)"""
    # sorted_tables : 서로 참조하는 테이블이 있으면 먼저 만들어야 할 테이블부터 정렬해 줌
    statements = [
        # .compile(engine) : PostgreSQL 문법에 맞는 SQL 문자열로 바꿈
        str(CreateTable(table).compile(engine)).strip() + ";"
        for table in Base.metadata.sorted_tables
    ]
    header = (
        "-- =============================================================\n"
        "-- database/schema.sql : ocean_data 테이블 정의 (자동 생성 파일)\n"
        "-- - backend/app/models/ 의 모델에서 core/init_db.py 가 만든 SQL입니다.\n"
        "-- - 직접 고치지 말고 모델을 고친 뒤 다시 생성합니다.\n"
        f"-- - 생성 시각: {datetime.now():%Y-%m-%d %H:%M}\n"
        "-- =============================================================\n\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)  # database/ 폴더가 없으면 만듦
    path.write_text(header + "\n\n".join(statements) + "\n", encoding="utf-8")


if __name__ == "__main__":
    tables = create_tables()
    print("DB에 있는 테이블:", tables)
    write_schema_sql()
    print("SQL 저장:", SCHEMA_FILE)
