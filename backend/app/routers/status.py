# =============================================================================
# routers/status.py : 카운터(router) - 현황판 주문을 받아 주방장(services)에게 넘기는 곳
# -----------------------------------------------------------------------------
# - 카운터는 요리하지 않습니다. 주문(주소·옵션)을 확인하고, 주방장에게 넘기고, 번호표(상태 코드)를 붙여 돌려줍니다.
# - 메뉴판 (note/2.router.md 1번)
#     GET /api/status?spot=애월 : 지점 하나의 지금 상태 (수온·파고·바람·물때·등급·브리핑)
#     GET /api/spots            : 지점 24곳 요약 목록 (카드 배치용)
#     GET /api/warnings         : 지금 살아 있는 특보·최근 태풍 (특보 띠)
# - response_model=... : 응답 모양(영수증 양식, schemas/status.py). 붙이면 FastAPI 가
#     응답이 그 모양인지 검사하고, 양식에 있는 칸만 내보내고, /docs 에 응답 모양을 보여 줍니다. (12-17)
#
# [외부 라이브러리] 설치: pip install fastapi sqlalchemy
#   - fastapi    0.167.0 : APIRouter(메뉴 묶음), Depends(출입증 자동 발급), HTTPException(오류 번호표)
#   - SQLAlchemy 2.1.10  : Session 자료형 표시
# =============================================================================

# --- 외부 라이브러리 ---
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

# --- 우리 프로젝트 모듈 ---
from app.core.database import get_db  # 요청마다 창고 출입증(세션)을 빌려주고 끝나면 반납
from app.schemas.status import SpotStatus, SpotSummary, WarningStatus  # 응답 모양
from app.services import status as status_service  # as : 가져온 모듈에 다른 이름 붙이기

# prefix="/api" : 이 카운터의 모든 주소 앞에 /api 가 붙음
# tags=["status"] : /docs 화면에서 "status" 묶음으로 보임
router = APIRouter(prefix="/api", tags=["status"])


# responses={404: ...} : 200 말고 나올 수 있는 번호표를 /docs 에 적어 둠 (동작은 바꾸지 않음)
@router.get("/status", response_model=SpotStatus, responses={404: {"description": "없는 지점"}})
def spot_status(spot: str, db: Session = Depends(get_db)):
    """지점 하나의 지금 상태. 예) /api/status?spot=애월

    - spot: str : 주소의 ?spot=... 값. 빠뜨리면 FastAPI 가 알아서 422 번호표로 돌려보냄
    - db: Session = Depends(get_db) : FastAPI 가 get_db() 를 불러 출입증을 만들어 넣어 줌.
      요청이 끝나면 get_db 의 finally 가 출입증을 반납
    """
    result = status_service.get_spot_status(db, spot)
    if result is None:
        # HTTPException : 이 줄에서 함수를 멈추고, 번호표(404)와 안내 문구를 손님에게 돌려줌
        raise HTTPException(status_code=404, detail=f"없는 지점입니다: {spot}")
    return result


# list[SpotSummary] : SpotSummary 모양이 여러 개 들어 있는 목록
@router.get("/spots", response_model=list[SpotSummary])
def spots(db: Session = Depends(get_db)):
    """지점 24곳의 요약 목록 (이름·좌표·등급·수온·파고·풍속·최신 아님 여부)."""
    return status_service.get_all_spots(db)


@router.get("/warnings", response_model=WarningStatus)
def warnings(db: Session = Depends(get_db)):
    """지금 살아 있는 특보 이름 목록, 가장 최근 발표 원문, 최근 태풍정보."""
    return status_service.get_warning_status(db)
