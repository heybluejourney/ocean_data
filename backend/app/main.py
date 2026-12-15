# =============================================================================
# main.py : FastAPI 앱의 시작점(진입점)
# -----------------------------------------------------------------------------
# - 서버를 켜면 가장 먼저 읽히는 파일입니다.
#   실행: (backend 폴더에서) uvicorn app.main:app --reload
#     · app.main  → app 폴더 안의 main.py 파일
#     · :app      → 그 파일 안의 app 변수(아래에서 만드는 FastAPI 객체)
#     · --reload  → 코드를 저장하면 서버가 자동으로 다시 시작됨 (개발용 옵션)
# - 이 파일은 "앱을 만들고, 라우터(API 묶음)를 연결하는 일"만 합니다.
#   실제 API 코드는 routers/ 폴더에 나눠 둡니다.
#
# [외부 라이브러리] 설치: pip install fastapi "uvicorn[standard]"
#   - fastapi  0.167.0 : 파이썬으로 웹 API 서버를 만드는 프레임워크
#   - uvicorn  0.56.0  : FastAPI 앱을 실제로 실행해 주는 웹 서버 (import 하지는 않음)
# =============================================================================

# --- 외부 라이브러리 ---
from fastapi import FastAPI

# --- 우리 프로젝트 모듈 ---
# routers 폴더의 health.py 를 가져옵니다. (서버 상태 확인용 API)
from app.routers import health

# FastAPI 앱 객체를 만듭니다.
# title 은 자동 API 문서(http://localhost:8000/docs) 맨 위에 표시되는 이름입니다.
app = FastAPI(title="Ocean Data Dashboard")

# include_router : 다른 파일에 만들어 둔 라우터(APIRouter)를 앱에 연결합니다.
# 연결해야만 그 안의 API 주소(/api/health 등)가 실제로 동작합니다.
# 새 API 파일을 routers/ 에 추가하면, 여기에 include_router 한 줄을 더 쓰면 됩니다.
app.include_router(health.router)
