# =============================================================================
# routers/recommend.py : 카운터(router) - "어느 방향이 좋아요?" 주문을 받는 곳
# -----------------------------------------------------------------------------
# - 메뉴판
#     POST /api/regions/recommend : 조건(활동·제외 지점)을 body 로 받아 동·서·남·북 중 좋은 방향 추천
# - 왜 GET 이 아니라 POST 인가 (12-17 결정)
#     손님이 "무엇을 하려는지"(활동)와 "빼고 싶은 지점" 같은 조건을 주문서(body, JSON)로 보내기 때문입니다.
#     GET 은 주소 뒤 ?a=1&b=2 로만 값을 보내서, 목록(exclude_spots) 같은 값을 담기에 불편합니다.
#     24곳의 바다 값은 손님이 보내지 않고 서버가 DB 에서 직접 읽습니다. (조작 방지)
# - 이 요청은 DB 를 바꾸지 않습니다. 같은 조건·같은 데이터면 언제나 같은 결과가 나옵니다.
#
# [외부 라이브러리] 설치: pip install fastapi sqlalchemy
#   - fastapi    0.167.0 : APIRouter, Depends, HTTPException
#   - SQLAlchemy 2.1.10  : Session 자료형 표시
# =============================================================================

# --- 외부 라이브러리 ---
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.core.database import get_db
from app.schemas.recommend import RecommendRequest, RecommendResult
from app.services import recommend as recommend_service

router = APIRouter(prefix="/api", tags=["recommend"])


@router.post(
    "/regions/recommend",
    response_model=RecommendResult,
    responses={422: {"description": "모르는 활동 이름, 잘못된 자료형, 없는 지점 이름"}},
)
def recommend_region(req: RecommendRequest, db: Session = Depends(get_db)):
    """조건에 맞춰 제주 동·서·남·북 중 지금 바다가 가장 좋은 방향을 추천합니다.

    - req: RecommendRequest : 매개변수 자료형이 Pydantic 모델이면, FastAPI 는 이 값을
      요청 body(JSON)에서 읽어 양식대로 검사합니다. 양식에 안 맞으면 함수에 들어오기 전에 422.
    - 금지(풍랑·태풍 특보) 지점은 어떤 활동이든 추천하지 않습니다.
    """
    try:
        return recommend_service.get_recommendation(db, req.activity, req.exclude_spots)
    except recommend_service.UnknownSpotError as error:
        # 양식(자료형)은 맞지만 값의 뜻이 틀린 경우 → FastAPI 의 검사 실패와 같은 422 로 맞춤
        raise HTTPException(status_code=422, detail=str(error))
