# =============================================================================
# core/config.py : 환경 설정 값 읽기
# -----------------------------------------------------------------------------
# - 프로젝트 맨 위 폴더의 .env 파일을 읽어서 settings 객체 하나로 모아 둡니다.
# - 다른 파일에서는 아래처럼 꺼내 씁니다.
#       from app.core.config import settings
#       settings.database_url
# - 왜 .env 에 따로 두나?
#   DB 비밀번호·AI 토큰 같은 비밀 값을 코드에 직접 쓰면 GitHub 에 그대로 올라갑니다.
#   그래서 비밀 값은 .env(Git 제외)에 두고, 키 이름만 .env.example 로 공유합니다.
#
# [외부 라이브러리] 설치: pip install pydantic-settings
#   - pydantic-settings 2.16.4 : .env 파일·환경변수를 읽어 파이썬 클래스 속성으로 넣어 줌
#   - (함께 설치됨) pydantic 2.14.4     : 값의 자료형(str, int 등)을 검사·변환
#   - (함께 설치됨) python-dotenv 1.2.4 : .env 파일을 읽는 역할
# =============================================================================

# --- 기본 내장 모듈 ---
from pathlib import Path  # 파일·폴더 경로를 객체로 다루는 모듈 (윈도우/맥 경로 차이를 알아서 처리)

# --- 외부 라이브러리 ---
from pydantic_settings import BaseSettings, SettingsConfigDict

# 프로젝트 맨 위 폴더(.env 가 있는 곳)의 경로를 구합니다.
#   __file__        → 지금 이 파일(config.py)의 경로
#   .resolve()      → 상대 경로를 전체(절대) 경로로 바꿈
#   .parents[3]     → 위로 몇 단계 올라간 폴더
#                     [0] core → [1] app → [2] backend → [3] 프로젝트 맨 위 폴더
# 이렇게 하면 어느 폴더에서 서버를 실행하든 항상 같은 .env 를 찾습니다.
ROOT = Path(__file__).resolve().parents[3]  # 프로젝트 맨 위 폴더


class Settings(BaseSettings):
    """설정 값 묶음.

    BaseSettings 를 상속하면, 아래 속성 이름과 같은 키를 .env 에서 찾아 값을 넣어 줍니다.
    (대소문자는 구분하지 않음: .env 의 DATABASE_URL → database_url)
    """

    # model_config : 이 설정 클래스가 어떻게 동작할지 정하는 옵션
    #   - env_file=ROOT / ".env" → 맨 위 폴더의 .env 파일을 읽음
    #                              (Path 객체는 / 연산자로 경로를 이어 붙일 수 있음)
    #   - extra="ignore"         → .env 에 아래에 없는 키가 있어도 오류 없이 무시
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # "이름: 자료형 = 기본값" 형식입니다.
    # .env 에 값이 있으면 그 값을, 없으면 = 뒤의 기본값을 사용합니다.
    database_url: str = ""                             # PostgreSQL 접속 주소 (2주차에 사용)
    gemini_api_key: str = ""                           # Google AI Studio(Gemini) API 키 (비밀 값 → .env 에만 작성)
                                                       # 결제를 연결하지 않은 프로젝트의 키라서 무료 등급으로 동작
    gemini_model: str = ""                             # 브리핑 모델. 비어 있으면 아래 기본값을 씀 (common/ai_client.py)
    ai_timeout: float = 15.0                           # AI 응답을 기다리는 최대 시간(초). 넘으면 기본 문장으로 대신함
    # --- AI 토큰 사용량 한도 (common/ai_client.py) ---
    #   토큰(token) : AI 가 글자를 세는 단위. 한글은 대략 1~2글자가 1토큰
    #   한도를 넘으면 AI 를 부르지 않고 기본 문장을 씀 → 무료 한도가 바닥나거나 요금이 생기는 것을 막음
    ai_max_output_tokens: int = 300                    # 답 1번의 최대 길이(토큰). 2~3문장이면 100 안팎
    ai_daily_calls_per_spot: int = 2                   # 지점 1곳의 하루 최대 호출 횟수 (services/briefing.py, 0 이면 제한 없음)
                                                       # 다 쓰면 그 지점은 다음 날까지 기본 문장
    ai_daily_call_limit: int = 50                      # 모든 지점을 합친 하루 최대 호출 횟수 (0 이면 제한 없음)
                                                       # 지점 24곳 × 2번 = 48 이라 보통은 지점 한도가 먼저 걸림 (안전장치)
    ai_daily_token_limit: int = 100_000                # 하루 최대 토큰 수 = 보낸 대본 + 받은 답 (0 이면 제한 없음)
                                                       # 100_000 : 숫자 사이 _ 는 읽기 쉽게 끊은 것 (100000 과 같음)
    data_go_kr_api_key: str = ""                       # 공공데이터포털(data.go.kr) 인증키 (비밀 값 → .env 에만 작성)
                                                       # 2주차 데이터 수집(collectors/)에서 사용
    kma_apihub_key: str = ""                           # 기상청 API허브(apihub.kma.go.kr) 인증키 (비밀 값 → .env 에만 작성)
                                                       # 요청 파라미터 이름이 serviceKey 가 아니라 authKey 임
                                                       # 공공데이터포털 기상청 API 가 실패할 때 쓰는 예비 경로
    collect_on_startup: bool = True                    # 서버가 켜질 때 오래된 데이터를 수집할지 (collectors/startup.py)
                                                       # .env 에 COLLECT_ON_STARTUP=false 로 쓰면 끔
                                                       # (화면만 고칠 때 등. "false"·"0" 같은 글자를 pydantic 이 bool 로 바꿔 줌)


# 설정 객체를 한 번만 만들어 두고, 다른 파일에서는 이 settings 를 import 해서 씁니다.
settings = Settings()
