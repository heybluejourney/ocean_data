# =============================================================================
# models/typhoon.py : 기상청 태풍정보 테이블 (typhoon_info)
# -----------------------------------------------------------------------------
# - 데이터 출처: 공공데이터포털 15043565 기상청_태풍정보 조회서비스 (getTyphoonInfo)
#     요청 주소: https://apis.data.go.kr/1360000/TyphoonInfoService/getTyphoonInfo
# - 최근 3일 동안 발표된 태풍정보 1건 = 1행
# - 활동 중인 태풍이 없으면 API가 NO_DATA(03)를 주고, 이 테이블은 0행이 정상입니다.
#   (수집기에서 allow_empty=True)
#
# ※ 2026-12-11, 12-15 모두 태풍이 없어서 응답 항목을 실제로 확인하지 못했습니다.
#   그래서 응답 1건을 통째로 raw 열(JSONB)에 저장하고, 기상청 문서에 나온 주요 항목만 따로 꺼내 둡니다.
#   태풍 철(여름·가을)에 실제 응답을 보고 열을 다시 정리합니다.
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Float, Integer, String
# JSONB : PostgreSQL 전용 자료형. JSON 을 이진 형식으로 저장해서 안의 값으로 검색할 수 있음
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base


class TyphoonInfo(Base):
    """태풍정보 발표 1건 = 1행. 항목을 확실히 모르므로 일련번호(id)를 기본키로 씁니다."""

    __tablename__ = "typhoon_info"
    __table_args__ = {"comment": "기상청 태풍정보 최근 3일, 태풍이 없으면 0행 (공공데이터포털 15043565)"}

    # autoincrement : 행을 넣을 때마다 1, 2, 3 ... 번호를 DB가 자동으로 붙임
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, comment="일련번호 (자동)")
    typ_seq: Mapped[int | None] = mapped_column(Integer, comment="태풍 번호 (API: typSeq, 예상 항목)")
    issued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="발표 시각 (API: tmFc, 예상 항목)"
    )
    typ_name: Mapped[str | None] = mapped_column(String(50), comment="태풍 이름 (API: typName, 예상 항목)")
    latitude: Mapped[float | None] = mapped_column(Float, comment="중심 위도 (API: typLat, 예상 항목)")
    longitude: Mapped[float | None] = mapped_column(Float, comment="중심 경도 (API: typLon, 예상 항목)")
    location: Mapped[str | None] = mapped_column(String(100), comment="위치 설명 (API: typLoc, 예상 항목)")
    raw: Mapped[dict] = mapped_column(JSONB, comment="응답 1건 원본 전체 (항목 확인 전이라 통째로 보관)")

    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        return f"<TyphoonInfo {self.typ_seq}호 {self.typ_name} {self.issued_at}>"
