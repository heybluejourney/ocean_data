# =============================================================================
# routers/health.py : 서버 상태 확인(헬스 체크) API
# -----------------------------------------------------------------------------
# - GET /api/health 로 요청하면 {"status": "ok"} 를 돌려줍니다.
# - "서버가 켜져 있고 응답할 수 있는지"만 확인하는 가장 단순한 API 입니다.
#   (배포 후 점검, 프론트엔드 연결 테스트 등에 사용)
#
# [외부 라이브러리] 설치: pip install fastapi
#   - fastapi 0.167.0 : APIRouter 로 API 주소들을 파일별로 나눠 관리
# =============================================================================

# --- 외부 라이브러리 ---
from fastapi import APIRouter

# APIRouter : API 주소들을 한 묶음으로 모아 두는 객체입니다.
#   - prefix="/api"   → 이 라우터의 모든 주소 앞에 /api 가 붙습니다.
#                       (아래 "/health" → 실제 주소는 "/api/health")
#   - tags=["health"] → /docs 문서 화면에서 API 를 "health" 그룹으로 묶어 보여줍니다.
# 이 router 는 main.py 에서 app.include_router(health.router) 로 앱에 연결됩니다.
router = APIRouter(prefix="/api", tags=["health"])


# @router.get("/health") : "데코레이터" 문법입니다.
#   바로 아래 함수를 "GET 방식으로 /health 주소에 요청이 오면 실행할 함수"로 등록합니다.
#   (GET = 데이터를 조회할 때 쓰는 HTTP 요청 방식)
@router.get("/health")
def health():
    # 파이썬 딕셔너리를 return 하면 FastAPI 가 자동으로 JSON 으로 바꿔 응답합니다.
    return {"status": "ok"}
