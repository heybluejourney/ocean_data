# =============================================================================
# models/cctv.py : 제주시 월파 감시 CCTV 테이블 (jeju_cctv)
# -----------------------------------------------------------------------------
# - 식당으로 치면 "선반 배치도"의 CCTV 칸입니다.
#   어느 칸(열)에 어떤 재료(값)를 둘지 정합니다.
# - 데이터 출처: 공공데이터포털 15109165 제주특별자치도 제주시_월파 감시 CCTV 조회 서비스
#     요청 주소: https://apis.data.go.kr/6510000/waveoverCctvInfoService/getWaveoverCctvList
#     응답 1건 예: {"dataCd": "51", "laCrdnt": "33.517967", "loCrdnt": "126.528205",
#                  "spotSe": "W", "spotNm": "탑동서부두",
#                  "cctvUrl": "http://.../playlist.m3u8", "useYn": "Y"}
# - 이 테이블은 "최신 목록"만 둡니다.
#   수집기가 새 목록을 받는 데 성공하면 통째로 교체합니다. (과거 목록은 보관하지 않음)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : 파이썬 클래스로 테이블을 정의하는 ORM
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime  # 날짜+시각 자료형
from decimal import Decimal  # 소수를 오차 없이 정확하게 다루는 자료형 (위도·경도용)

# --- 외부 라이브러리 ---
from sqlalchemy import Boolean, DateTime, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

# --- 우리 프로젝트 모듈 ---
from app.core.database import Base  # 모든 모델의 부모 클래스


class JejuCctv(Base):
    """제주시 월파 감시 CCTV 1대 = 1행.

    SQLAlchemy 2.x 문법 읽는 법
      열이름: Mapped[파이썬 자료형] = mapped_column(DB 자료형, 옵션...)
        - Mapped[str]        : 파이썬에서는 str로 다룸. 빈 값(NULL) 불가
        - Mapped[str | None] : 빈 값(NULL) 허용
        - primary_key=True   : 기본키. 행을 하나로 구별하는 값 (중복·빈 값 불가)
        - comment="..."      : DB에 남는 열 설명 (psql에서 \\d+ 테이블명 으로 볼 수 있음)
    """

    # __tablename__ : DB에 만들어질 실제 테이블 이름
    __tablename__ = "jeju_cctv"
    # __table_args__ : 테이블 전체에 붙는 옵션. 여기서는 테이블 설명만 남김
    __table_args__ = {"comment": "제주시 월파 감시 CCTV 최신 목록 (공공데이터포털 15109165)"}

    # CCTV 코드. API의 dataCd ("51" 같은 문자열)
    #   숫자처럼 보여도 계산할 값이 아니라 "이름표"라서 문자열로 둡니다. (앞자리 0이 사라지는 것도 방지)
    #   2026-12-11 확인: 19건 모두 서로 달라서 기본키로 씁니다.
    cctv_code: Mapped[str] = mapped_column(
        String(10), primary_key=True, comment="CCTV 코드 (API: dataCd)"
    )

    # 설치 지점 이름. API의 spotNm (예: "탑동서부두")
    spot_name: Mapped[str] = mapped_column(
        String(100), comment="지점 이름 (API: spotNm)"
    )

    # 지점 구분. API의 spotSe. 2026-12-11에는 19건 모두 "W"(월파 감시로 추정)
    spot_type: Mapped[str | None] = mapped_column(
        String(10), comment="지점 구분 코드 (API: spotSe)"
    )

    # 위도·경도. API에서는 "33.517967" 같은 문자열로 오므로 수집기에서 숫자로 바꿔 넣습니다.
    #   Numeric(9, 6) : 전체 9자리 중 소수점 아래 6자리 (예: 126.528205)
    #   float 대신 Numeric을 쓰는 이유: 좌표 값이 저장·조회 중에 미세하게 바뀌지 않게 하려고
    latitude: Mapped[Decimal | None] = mapped_column(
        Numeric(9, 6), comment="위도 (API: laCrdnt)"
    )
    longitude: Mapped[Decimal | None] = mapped_column(
        Numeric(9, 6), comment="경도 (API: loCrdnt)"
    )

    # 영상 스트리밍 주소. API의 cctvUrl (HLS 형식 .m3u8, http)
    #   ※ http 주소라서 https로 배포한 페이지에서는 브라우저가 재생을 막을 수 있음 (mixed content)
    stream_url: Mapped[str | None] = mapped_column(
        String(300), comment="영상 스트리밍 주소 HLS .m3u8 (API: cctvUrl)"
    )

    # 사용 여부. API의 useYn ("Y"/"N")을 True/False로 바꿔 넣습니다.
    is_active: Mapped[bool] = mapped_column(
        Boolean, comment="사용 여부 (API: useYn, Y=True)"
    )

    # 수집 시각: 이 행을 공공 API에서 받아 온 시각
    #   DateTime(timezone=True) : PostgreSQL의 timestamptz. 시간대(+09:00)까지 저장
    #   대시보드에서 "언제 받은 데이터인지" 보여 주고, 오래되면 "최신 아님"으로 표시할 때 씁니다.
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="수집 시각 (공공 API에서 받아 온 시각)"
    )

    def __repr__(self) -> str:
        """print(객체) 했을 때 보기 좋게 보여 주는 문자열 (디버깅용)"""
        return f"<JejuCctv {self.cctv_code} {self.spot_name}>"
