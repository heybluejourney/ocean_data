# =============================================================================
# models/coast_point.py : 해안 지점 목록 테이블 (coast_point)
# -----------------------------------------------------------------------------
# - 조위관측소가 없는 해안 지점을 한곳에 모은 "지점 목록표"입니다.
#   TideBED(예측 조위)·ROMS(예측 수온·유속) 수집기는 이 표에 있는 지점만 받습니다.
# - 지점은 두 곳에서 옵니다.
#     1) cctv  : jeju_cctv 테이블 (제주시 월파 감시 CCTV 19곳의 위도·경도)
#     2) beach : collectors/jeju_points.py 의 BEACH_POINTS (직접 적은 해수욕장 좌표, 서귀포시 포함)
# - 좌표를 두 벌 둡니다.
#     latitude, longitude : 원래 위치 (CCTV 설치 위치 · 해수욕장). ROMS는 이 좌표 "주변 범위"로 받습니다.
#     tide_lat, tide_lon  : TideBED용 "바다 쪽" 좌표.
#                           TideBED는 좌표 한 점만 받고, 육지 좌표면 오류(resultCode 10)가 납니다.
#                           CCTV는 해안가 땅 위에 있어서 원래 좌표로는 19곳 모두 오류가 났습니다. (2026-12-16)
#                           그래서 주변 8방향으로 조금씩 옮겨 가며 호출해 보고, 처음 성공한 점을 저장합니다.
#                           → 처음 한 번만 찾고, 다음 수집부터는 저장된 값을 그대로 씁니다. (호출 아끼기)
# - 만드는 수집기: collectors/coast_point.py (jeju_cctv 를 받은 뒤에 실행)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형
from decimal import Decimal  # 오차 없는 소수 (위도·경도)

# --- 외부 라이브러리 ---
from sqlalchemy import DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base  # 모든 모델의 부모 클래스


class CoastPoint(Base):
    """해안 지점 1곳 = 1행."""

    __tablename__ = "coast_point"
    __table_args__ = {"comment": "TideBED·ROMS를 받을 해안 지점 목록 (제주시 CCTV + 해수욕장)"}

    # 지점 ID. 출처를 앞에 붙여 겹치지 않게 만듭니다.
    #   예: "cctv_51" (CCTV 코드 51), "beach_표선" (해수욕장 이름)
    point_id: Mapped[str] = mapped_column(
        String(30), primary_key=True, comment="지점 ID (cctv_코드 / beach_이름)"
    )
    # 화면에 보여 줄 이름 (예: "곽지해수욕장 상황실", "표선")
    name: Mapped[str] = mapped_column(String(100), comment="지점 이름")
    # 행정시. 제주시 / 서귀포시 (CCTV는 제주시 API라서 모두 제주시. 우도·추자도도 제주시)
    city: Mapped[str] = mapped_column(String(10), comment="행정시 (제주시 / 서귀포시)")
    # 출처 구분: "cctv" 또는 "beach"
    source: Mapped[str] = mapped_column(String(10), comment="출처 (cctv: jeju_cctv / beach: jeju_points.py)")
    # CCTV 코드 (jeju_cctv.cctv_code). 해수욕장은 NULL
    source_code: Mapped[str | None] = mapped_column(String(10), comment="CCTV 코드 (jeju_cctv.cctv_code)")

    # 원래 위치. Numeric(9, 6) : 전체 9자리 중 소수점 아래 6자리
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), comment="원래 위치 위도 (ROMS 범위의 중심)")
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), comment="원래 위치 경도 (ROMS 범위의 중심)")

    # TideBED용 바다 쪽 좌표. 주변 0.03° 안에서 못 찾으면 NULL → 그 지점은 TideBED를 받지 않음
    tide_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="TideBED용 바다 쪽 위도")
    tide_lon: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), comment="TideBED용 바다 쪽 경도")

    # 이 지점을 마지막으로 추가·변경한 시각
    #   coast_point 는 통째로 교체하지 않고 바뀐 지점만 고치므로, 변경이 없으면 이 값도 그대로입니다.
    #   "마지막으로 확인한 시각"은 collect_log 의 last_success_at 에 있습니다.
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="이 지점을 마지막으로 추가·변경한 시각"
    )

    def __repr__(self) -> str:
        return f"<CoastPoint {self.point_id} {self.name}>"
