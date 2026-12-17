# =============================================================================
# main.py : FastAPI 앱의 시작점(진입점)
# -----------------------------------------------------------------------------
# - 서버를 켜면 가장 먼저 읽히는 파일입니다.
#   실행: (backend 폴더에서) uvicorn app.main:app --reload
#     · app.main  → app 폴더 안의 main.py 파일
#     · :app      → 그 파일 안의 app 변수(아래에서 만드는 FastAPI 객체)
#     · --reload  → 코드를 저장하면 서버가 자동으로 다시 시작됨 (개발용 옵션)
# - 이 파일이 하는 일
#     1) 앱을 만들고, 라우터(API 묶음)를 연결합니다. 실제 API 코드는 routers/ 폴더에 나눠 둡니다.
#     2) 서버가 켜질 때 오래된 데이터를 공공 API 에서 새로 받습니다. (lifespan → collectors/startup.py)
#        서버를 켜지 않으면 수집도 하지 않습니다. 화면은 DB 에 남은 마지막 데이터를 보여 줍니다.
#     3) 화면(frontend/ 폴더)도 같이 열어 줍니다. → http://localhost:8000 에 접속하면 현황판 (12-16)
#        화면과 API 가 같은 주소(8000번)라서 CORS 문제가 없습니다.
#
# [외부 라이브러리] 설치: pip install fastapi "uvicorn[standard]"
#   - fastapi  0.167.0 : 파이썬으로 웹 API 서버를 만드는 프레임워크
#                        StaticFiles(파일 그대로 내주기), CORSMiddleware(다른 주소 허가)도 fastapi 에 들어 있음
#   - uvicorn  0.56.0  : FastAPI 앱을 실제로 실행해 주는 웹 서버 (import 하지는 않음)
# =============================================================================

# --- 기본 내장 모듈 ---
# asynccontextmanager : "시작할 때 할 일 → yield → 끝날 때 할 일" 모양의 함수를
#                       with 블록처럼 쓸 수 있게 바꿔 주는 장식자(데코레이터)
from contextlib import asynccontextmanager
from pathlib import Path  # 파일·폴더 경로 다루기 (frontend 폴더 위치 찾기)

# --- 외부 라이브러리 ---
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# --- 우리 프로젝트 모듈 ---
# routers 폴더의 카운터들을 가져옵니다.
#   health : 서버 상태 확인용 API (/api/health)
#   status : 현황판 API (/api/status, /api/spots, /api/warnings)
#   recommend : 방향 추천 API (POST /api/regions/recommend)
from app.core.config import settings
from app.routers import health, recommend, status
from collectors.startup import start_in_background


@asynccontextmanager
async def lifespan(app: FastAPI):
    """서버의 일생(lifespan): yield 앞은 '켜질 때', yield 뒤는 '꺼질 때' 한 번 실행됩니다.

    - 켜질 때: 오래된 데이터만 수집하는 작업을 백그라운드 스레드로 시작하고 바로 넘어갑니다.
      → 수집이 몇 분 걸려도 서버는 곧바로 요청을 받습니다.
    - 아직 신선한 데이터(오늘 이미 받음, 1시간 안에 받음 등)는 건너뛰므로
      --reload 로 서버가 여러 번 다시 켜져도 API 호출이 반복되지 않습니다.
    - .env 에 COLLECT_ON_STARTUP=false 를 쓰면 수집하지 않습니다.
    """
    if settings.collect_on_startup:
        start_in_background()
    else:
        print("[startup] COLLECT_ON_STARTUP=false → 서버 시작 수집을 건너뜁니다.")
    yield  # 여기서 서버가 요청을 받으며 계속 동작합니다.
    # (꺼질 때 할 일은 없음. 수집 스레드는 daemon 이라 서버와 함께 끝남)


# FastAPI 앱 객체를 만듭니다.
# title    : 자동 API 문서(http://localhost:8000/docs) 맨 위에 표시되는 이름
# lifespan : 서버가 켜질 때·꺼질 때 실행할 함수 (위에서 만든 lifespan)
app = FastAPI(title="Ocean Data Dashboard", lifespan=lifespan)

# include_router : 다른 파일에 만들어 둔 라우터(APIRouter)를 앱에 연결합니다.
# 연결해야만 그 안의 API 주소(/api/health 등)가 실제로 동작합니다.
# 새 API 파일을 routers/ 에 추가하면, 여기에 include_router 한 줄을 더 쓰면 됩니다.
app.include_router(health.router)
app.include_router(status.router)
app.include_router(recommend.router)

# CORS 허가증: VS Code Live Server(5500번)로 화면을 열었을 때도 8000번 API 를 부를 수 있게 (note/1.frontend.md)
#   브라우저는 "다른 주소(포트)에서 온 화면"이 API 를 부르는 것을 기본으로 막습니다.
#   8000번으로 화면을 열면 같은 주소라 이 설정이 없어도 됩니다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5500", "http://127.0.0.1:5500"],
    # 이 가게 메뉴: GET(조회) + POST(방향 추천 /api/regions/recommend, 12-17)
    #   JSON body 를 보내는 POST 는 브라우저가 먼저 "보내도 돼요?"(preflight, OPTIONS 요청)를 묻습니다.
    #   여기에 POST 가 없으면 그 단계에서 막혀서 5500번 화면에서는 추천 요청을 보낼 수 없습니다.
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# 화면 파일 내주기: http://localhost:8000/ → frontend/index.html, /css/style.css → frontend/css/style.css
#   - parents[2] : main.py → [0] app → [1] backend → [2] 프로젝트 맨 위 폴더
#   - html=True  : 주소가 "/" 로 끝나면 index.html 을 보여 줌
#   - 반드시 include_router 뒤에 둡니다. "/" 는 모든 주소를 받기 때문에, 앞에 두면 /api/... 까지 가로챔
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
