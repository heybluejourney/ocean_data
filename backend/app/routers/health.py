# =============================================================================
# routers/health.py : 서버 상태 확인(헬스 체크) API
# -----------------------------------------------------------------------------
# - GET /api/health 로 요청하면 백엔드·DB·AI 상태를 한 번에 돌려줍니다. (12-16 확장)
#     {"status": "ok", "backend": "ok", "db": {...}, "ai": {...}}
#   처음에는 {"status": "ok"} 만 돌려주는 가장 단순한 API 였습니다.
# - 화면이 안 뜰 때 "DB 가 꺼졌나? AI 키가 없나?"를 바로 확인하는 용도입니다.
# - 점검 내용(계산)은 주방장(services/health.py)이 만들고, 카운터는 넘기기만 합니다.
# - 응답 모양은 schemas/health.py 의 Health 입니다. (12-17)
#
# [외부 라이브러리] 설치: pip install fastapi
#   - fastapi 0.167.0 : APIRouter 로 API 주소들을 파일별로 나눠 관리
# =============================================================================

# --- 외부 라이브러리 ---
from fastapi import APIRouter

# --- 우리 프로젝트 모듈 ---
from app.schemas.health import Health  # 응답 모양 (영수증 양식)
from app.services.health import get_health

# APIRouter : API 주소들을 한 묶음으로 모아 두는 객체입니다.
#   - prefix="/api"   → 이 라우터의 모든 주소 앞에 /api 가 붙습니다.
#                       (아래 "/health" → 실제 주소는 "/api/health")
#   - tags=["health"] → /docs 문서 화면에서 API 를 "health" 그룹으로 묶어 보여줍니다.
# 이 router 는 main.py 에서 app.include_router(health.router) 로 앱에 연결됩니다.
router = APIRouter(prefix="/api", tags=["health"])


# @router.get("/health") : "데코레이터" 문법입니다.
#   바로 아래 함수를 "GET 방식으로 /health 주소에 요청이 오면 실행할 함수"로 등록합니다.
#   (GET = 데이터를 조회할 때 쓰는 HTTP 요청 방식)
# response_model=Health : 돌려주는 dict 가 Health 모양인지 검사하고, 그 모양대로 JSON 으로 바꿔 응답합니다.
@router.get("/health", response_model=Health)
def health():
    # DB 가 꺼져 있어도 200 으로 응답하고, 내용의 "status": "degraded" 로 알려 줍니다.
    return get_health()
