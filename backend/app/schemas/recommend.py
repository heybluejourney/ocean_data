# =============================================================================
# schemas/recommend.py : 방향 추천 API 의 주문서(요청)와 영수증(응답) 양식
# -----------------------------------------------------------------------------
# - POST /api/regions/recommend 가 쓰는 모양입니다. (routers/recommend.py)
# - 요청(RecommendRequest) : 손님이 body(JSON)에 담아 보내는 "조건"
#     {"activity": "서핑", "exclude_spots": ["함덕해수욕장"]}
#   항·포구·부두·추자도는 손님이 적지 않아도 서버가 항상 뺍니다. (services/recommend.py 의 is_auto_excluded)
#   FastAPI 가 이 양식으로 검사해서, 모르는 활동 이름이나 자료형이 틀린 값은 422 로 돌려보냅니다.
# - 응답(RecommendResult) : 동·서·남·북 중 어디가 좋은지 + 방향별 점수 + 지점별 점수
# - 24곳의 바다 값은 손님이 보내지 않습니다. 서버가 DB 에서 직접 읽습니다.
#   (손님이 값을 보내면 파고를 0 으로 바꿔 보내는 식의 조작이 가능해지기 때문, 12-17 결정)
#
# [외부 라이브러리] 설치: pip install fastapi  (pydantic 이 함께 설치됨)
#   - pydantic 2.14.4 : BaseModel(양식 클래스), Field(칸 설명·제한값)
# =============================================================================

# --- 기본 내장 모듈 ---
from typing import Literal  # Literal["a", "b"] : 이 값들 중 하나만 올 수 있다는 자료형 표시

# --- 외부 라이브러리 ---
from pydantic import BaseModel, Field

# --- 우리 프로젝트 모듈 ---
from app.schemas.status import Level  # "금지"·"위험"·"현장확인필요"·"좋음" (등급 4가지)

# 활동 종류와 방향. 서비스(services/recommend.py)도 이 이름을 그대로 씁니다.
Activity = Literal["해수욕", "서핑", "낚시", "산책"]
Direction = Literal["동", "서", "남", "북"]


class RecommendRequest(BaseModel):
    """손님이 보내는 조건 (주문서).

    - 칸을 빼고 보내면 기본값을 씁니다. body 를 {} 로 보내면 "해수욕, 제외 지점 없음"
    """

    activity: Activity = Field(
        default="해수욕",
        description="하려는 활동. 활동마다 알맞은 파고·풍속이 달라서 점수가 바뀝니다",
    )
    # list[str] : 글자 여러 개가 든 목록
    # max_length=24 : 목록 길이 제한 (지점이 24곳이라 그보다 많이 보낼 이유가 없음)
    exclude_spots: list[str] = Field(
        default=[],
        max_length=24,
        description="추천에서 더 뺄 지점 이름. 없는 이름이 섞이면 422. "
                    "항·포구·부두·추자도는 적지 않아도 항상 빠짐 (응답의 auto_excluded)",
        examples=[["함덕해수욕장"]],
    )


class SpotScore(BaseModel):
    """지점 하나의 점수."""

    spot: str = Field(description="지점 이름")
    direction: Direction = Field(description="한라산 기준으로 이 지점이 있는 방향")
    level: Level = Field(description="바다상태 등급 (GET /api/spots 와 같은 규칙)")
    wave_height: float | None = Field(description="파고 (m)")
    wind_speed: float | None = Field(description="풍속 (m/s)")
    score: float = Field(description="0~100. 등급 60% + 활동 적합도 40%. 금지 지점은 0")
    eligible: bool = Field(description="추천 대상인지. 금지 지점은 false")


class RegionScore(BaseModel):
    """방향 하나(동·서·남·북)의 집계."""

    direction: Direction
    score: float | None = Field(description="추천 대상 지점들의 평균 점수. 대상이 하나도 없으면 null")
    spot_count: int = Field(description="이 방향에서 계산에 들어간 지점 수 (제외 지점 뺌)")
    eligible_count: int = Field(description="그중 추천 대상(금지 아님) 지점 수")
    level_counts: dict[str, int] = Field(description='등급별 지점 수. 예) {"좋음": 3, "위험": 1}')
    best_spot: str | None = Field(description="이 방향에서 점수가 가장 높은 지점")
    spots: list[SpotScore] = Field(description="이 방향의 지점별 점수 (높은 순)")


class RecommendResult(BaseModel):
    """추천 결과 (영수증)."""

    activity: Activity = Field(description="요청한 활동")
    best: Direction | None = Field(description="가장 좋은 방향. 모든 지점이 금지면 null")
    reason: str = Field(description="추천 이유 한 줄", examples=["서쪽: 평균 82.0점, 좋음 4곳 (협재해수욕장)"])
    stale: bool = Field(description="재료 중 오래된 데이터가 있으면 true (화면의 '최신 아님'과 같은 기준)")
    auto_excluded: list[str] = Field(description="서버 규칙으로 자동으로 뺀 지점 (항·포구·부두·추자도)")
    regions: list[RegionScore] = Field(description="방향별 집계 (점수 높은 순, 대상 없는 방향은 맨 뒤)")
