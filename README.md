# ocean_data · 제주 바다 실시간 현황판

제주 해안 24곳의 **지금 바다 상태**를 한 화면에 보여 주는 대시보드입니다.
공공 API에서 기상·해양 데이터(관측·예보·특보)를 모아 PostgreSQL에 저장하고, 지점마다 등급(좋음·현장확인필요·위험·금지)을 계산한 뒤, Google Gemini로 2~3문장짜리 브리핑을 만들어 보여 줍니다.

FastAPI로 처음 직접 설계·구현한 백엔드 서버이고, 포트폴리오용 개인 프로젝트입니다.

```
공공 API 수집 → DB 적재 → 지금 상태 계산(규칙으로 등급) → AI 브리핑 문장 → 대시보드 표시
```

> 지난 기록을 분석하는 대시보드가 아니라 **지금 이 순간의 현황판**입니다. DB에는 제주 지역의 최신 데이터만 남겨 둡니다.

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 실시간 수집 | 서버를 켤 때 공공 API 13종 중 **오래된 데이터만** 새로 받아요. 실패하면 기존 데이터를 그대로 지켜요 |
| 등급 계산 | 파고·풍속·특보로 등급을 **코드 규칙**이 정해요. 같은 값이면 언제나 같은 등급이에요 |
| AI 브리핑 | 등급과 숫자를 Gemini에 주고 안내 문장만 받아요. 답에 등급이 빠지면 버리고 기본 문장을 써요 |
| 신선도 표시 | 데이터가 오래되면 화면에 "최신 아님"을 표시해요 |
| 현황판 화면 | 권역(제주시·서귀포시·우도·추자도)별로 접고 펼치는 지점 카드, 지점 상세, 특보 띠, 5분 자동 갱신 |
| 상태 점검 | `/api/health`로 DB 연결, AI 키·마지막 호출 결과와 오늘 사용량을 확인해요 |
| 테스트 | pytest 196개. Gemini·공공 API는 가짜 응답으로 시험해서 토큰을 쓰지 않아요 |

### 등급 규칙

| 등급 | 조건 |
| --- | --- |
| 금지 | 풍랑·태풍 특보 발효 중 |
| 위험 | 파고 1.5m 이상 또는 풍속 10m/s 이상 |
| 좋음 | 파고 0.5m 이하 그리고 풍속 5m/s 이하 |
| 현장확인필요 | 위험과 좋음 사이 (값이 비어 있을 때도) |

## 기술 스택

| 구분 | 기술 |
| --- | --- |
| 백엔드 | Python, FastAPI, Uvicorn |
| 데이터베이스 | PostgreSQL (로컬), SQLAlchemy 2.x ORM, psycopg 3 |
| 설정 | pydantic-settings (`.env`) |
| AI | Google Gemini API (Google AI Studio 개인 키, 무료 등급, 기본 모델 `gemini-3.5-flash-lite`) |
| 프론트엔드 | HTML, CSS, JavaScript (프레임워크 없음) |
| 테스트 | pytest |
| 버전 관리 | Git, GitHub |

실행 환경은 모두 로컬이에요. 로컬 서버(`localhost:8000`), 로컬 DB(`ocean_data`), 개인 계정의 Gemini API 키를 씁니다.

## 데이터 출처

| 기관 | 데이터 |
| --- | --- |
| 기상청 | 단기예보, 중기해상예보, 중기기온예보, 기상특보, 태풍정보 |
| 국립해양조사원 | 조위관측, 조석예보(만조·간조), TideBED 예측 조위, ROMS 예측 수온·해류 |
| 한국천문연구원 | 음양력, 해·달 출몰 |
| 제주시 | 월파 감시 CCTV 위치 |

공공데이터포털(data.go.kr)과 기상청 API허브의 인증키로 받아요. 

## 구조

FastAPI 프로젝트 구조 틀에 맞춰 역할별로 폴더를 나눴어요. 노트에서는 식당에 비유해서 설명해요.

```
손님(화면) ── GET /api/status?spot=애월
   │
routers/       카운터    주소를 받고 응답을 돌려줌
   │
services/      주방장    지금 값 고르기 · 신선도 · 등급 · 브리핑
   │      └─ common/ai_client.py  외부 전문가(Gemini)에게 전화
   │
repositories/  창고 직원  DB에서 "지금에 해당하는 한 줄"을 꺼냄
   │
models/        선반 배치도  테이블 정의 (14개)
   ▲
collectors/    입고 담당  공공 API → 손질 → DB 저장 (서버 켤 때 실행)
```

- AI는 `services`에서만 불러요. 브라우저에서 Gemini를 직접 부르지 않아서 키가 화면 쪽에 드러나지 않아요.
- AI는 지점 하나를 볼 때(`/api/status`)만 불러요. 지점 목록(`/api/spots`)에서는 부르지 않아요.

## API

| 주소 | 설명 |
| --- | --- |
| `GET /api/spots` | 지점 24곳의 지금 상태 요약 (AI 안 부름) |
| `GET /api/status?spot=애월` | 지점 하나의 상세 상태와 AI 브리핑. 없는 지점이면 404 |
| `GET /api/warnings` | 지금 발효 중인 기상특보와 최근 태풍정보 |
| `POST /api/regions/recommend` | 조건(활동·제외 지점)을 body로 받아 제주 동·서·남·북 중 지금 바다가 좋은 방향을 추천 (AI 안 부름, 금지 지점은 추천 안 함, 항·포구·부두·추자도는 항상 제외) |
| `GET /api/health` | DB·AI 상태 점검과 오늘 AI 사용량 (점검할 때 AI를 새로 부르지는 않음) |
| `GET /` | 현황판 화면 (`frontend/`) |
| `GET /docs` | 자동 API 문서 (Swagger) |

응답의 키 이름은 snake_case로 통일했어요.

## AI 사용량 관리

##### 로컬서버에서 프로젝트 테스트용으로 오전 1시간 1회 확인: 하루 호출 2회로 한도를 만듦
무료 등급 키를 쓰기 때문에 서버가 스스로 멈추는 장치를 두었어요. 값은 `.env`에서 바꿀 수 있어요.

| 항목 | 기본값 | 뜻 |
| --- | --- | --- |
| `AI_MAX_OUTPUT_TOKENS` | 300 | 답 1개의 최대 길이 |
| `AI_DAILY_CALLS_PER_SPOT` | 2 | 지점 1곳의 하루 호출 횟수 (실제로 요청이 간 호출만 셈) |
| `AI_DAILY_CALL_LIMIT` | 50 | 서버 전체 하루 호출 횟수 |
| `AI_DAILY_TOKEN_LIMIT` | 100000 | 서버 전체 하루 토큰 |

- 재료(등급·파고·풍속 등)가 그대로면 저장해 둔 문장을 써서 AI를 다시 부르지 않아요.
- AI가 실패하면 5분 동안은 다시 부르지 않고 기본 문장을 써요.
- 1회 호출에 약 410 토큰을 써요(보내는 대본 약 330 + 받는 답 약 80). 지점 24곳 × 하루 2회면 최대 48회, 약 2만 토큰이에요. 자세한 계산은 [note/6.AI_briefing.md](note/6.AI_briefing.md)에 있어요.

## 폴더 구조

```
ocean_data/
├─ backend/
│  ├─ app/
│  │  ├─ main.py          # FastAPI 시작점. 라우터 연결, 서버 시작 수집, 화면 파일 내주기
│  │  ├─ core/            # config.py(.env 읽기), database.py(DB 연결), init_db.py(테이블 만들기)
│  │  ├─ models/          # ORM 모델 = 테이블 정의 (14개)
│  │  ├─ schemas/         # API 응답 모양 (Pydantic 응답 모델, /docs 에 표시)
│  │  ├─ repositories/    # DB 조회 함수 (지점·관측·예보·물때·특보·수집 장부)
│  │  ├─ services/        # status.py(상태·등급), warning.py(특보 해석), briefing.py(AI 브리핑), health.py(점검)
│  │  ├─ routers/         # API 주소 (status.py, health.py)
│  │  └─ common/          # ai_client.py(Gemini 호출·사용량 장부), prompt.py(대본·답 검사)
│  ├─ collectors/         # 공공 API 수집기 13개 + common.py(공통 도구) + startup.py(서버 시작 수집)
│  ├─ tests/              # pytest 테스트
│  ├─ pytest.ini
│  └─ requirements.txt
├─ database/              # schema.sql (모델에서 자동 생성)
├─ data/                  # 원본·가공 데이터 (Git 제외)
├─ frontend/              # 현황판 화면
│  ├─ index.html
│  ├─ css/style.css
│  ├─ js/api.js, app.js
│  └─ images/
├─ docs/                  # 기획·설계서, 운영 가이드, 트러블슈팅 보고서
├─ note/                  # 단계별 학습 노트 (식당 비유)
├─ .env                   # 실제 비밀값 (Git 제외)
├─ .env.example           # 키 이름만 적은 견본
└─ README.md
```

## 실행 방법 (Windows · PowerShell)

### 1. 준비

- Python, Git, PostgreSQL을 설치해요.
- 가상환경 활성화 스크립트가 막혀 있으면 한 번 풀어 둬요.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 2. 내려받기와 설치

```powershell
git clone https://github.com/heybluejourney/ocean_data.git
cd ocean_data
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
copy .env.example .env
```

VS Code에서는 `Ctrl+Shift+P` → **Python: Select Interpreter** → 이 폴더의 `.venv`를 골라요.

### 3. `.env` 채우기

| 키 | 값 |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://ocean_app:비밀번호@localhost:5432/ocean_data` |
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey)에서 만든 키 (비워 두면 AI 대신 기본 문장) |
| `DATA_GO_KR_API_KEY` | 공공데이터포털 일반 인증키(Decoding) |
| `KMA_APIHUB_KEY` | 기상청 API허브 인증키 |
| `COLLECT_ON_STARTUP` | 서버를 켤 때 수집할지 (`true` / `false`) |

DB와 앱 전용 계정(`ocean_app`)을 만드는 방법은 [main_db_setup.md](main_db_setup.md)에 있어요.

### 4. 테이블 만들기와 서버 켜기

```powershell
cd backend
python -m app.core.init_db            # 테이블 만들기 (처음 한 번)
uvicorn app.main:app --reload         # 서버 켜기 → 오래된 데이터만 자동 수집
```

- 현황판: http://localhost:8000/
- API 문서: http://localhost:8000/docs
- 상태 점검: http://localhost:8000/api/health

수집만 따로 돌릴 수도 있어요 (`backend` 폴더에서).

```powershell
python -m collectors.startup --dry-run   # 무엇을 수집할지 목록만 (API 호출 없음)
python -m collectors.startup             # 오래된 것만 수집
python -m collectors.short_forecast      # 수집기 하나만 (예: 단기예보)
```

### 5. 테스트

```powershell
cd backend
pytest              # 전체 (196개, 약 2초)
pytest -m "not db"  # DB 없이 도는 테스트만 (132개, DB가 꺼져 있어도 됨)
```

- Gemini와 공공 API는 실제로 부르지 않고 가짜 응답을 써요. 토큰과 호출 한도를 쓰지 않아요.
- DB 테스트(20개)는 실제 DB를 읽기만 하거나, 바꾼 내용을 끝에서 모두 취소(rollback)해요. DB가 꺼져 있으면 건너뛰어요.
- 무엇을 확인하는지는 [note/7.test.md](note/7.test.md)에 정리했어요.

## 문서

| 문서 | 내용 |
| --- | --- |
| [docs/01_기획설계서.md](docs/01_기획설계서.md) | 목표·범위, 요구사항, 시스템·데이터·수집·AI 설계, API·화면, 바뀐 점과 한계 |
| [docs/02_운영가이드.md](docs/02_운영가이드.md) | 서버 켜기, 수집 확인, `/api/health` 읽는 법, AI 사용량, 테스트, 백업 |
| [docs/03_트러블슈팅보고서.md](docs/03_트러블슈팅보고서.md) | 개발 중 만난 문제 11건의 원인과 해결, 자주 나는 실수 |
| [main_db_setup.md](main_db_setup.md) | DB·계정 만들기, 접속, 테이블 만들기, 수집기 실행 |
| [main_db_plan.md](main_db_plan.md) | 테이블·수집기 목록과 설계 |
| [fastapi.md](fastapi.md) | FastAPI 구조와 파일별 역할 |
| [note/](note/) | 단계별 학습 노트: 시스템 개요, 화면, 카운터, 주방장, DB·수집, 창고 직원, AI 브리핑, 테스트, 응답 양식(schemas) |

## 주의 사항

- `.env`(DB 비밀번호, API 키)는 커밋하지 않아요. 저장소를 public으로 바꾸면 커밋 기록까지 공개되므로 처음부터 넣지 않아요.
- Gemini 무료 등급은 보낸 내용이 구글 모델 개선에 쓰일 수 있어요. 대본에는 공개된 기상·해양 숫자만 들어가요.
- 서버를 켜지 않으면 수집도 하지 않아요. DB에는 마지막으로 받은 데이터가 남아 있고, 화면에 "최신 아님"으로 표시돼요.
