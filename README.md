# ocean_data

풀스택 과정 1차 프로젝트 구조를 직접 만들어 보며 익히는 개인 연습 저장소입니다.
제주 바다의 실시간 기상·해양 데이터(관측·예보·특보)를 수집해, 지금 상태를 대시보드로 보여주는 서비스를 목표로 합니다. 과정에서 제공하는 LLM API는 지점별 "지금 바다 브리핑" 문장을 만드는 데 씁니다. (분석 대시보드가 아닙니다)

```
데이터 수집 → DB 적재 → 지금 상태 계산(규칙으로 등급) → AI 브리핑 문장 → 대시보드 표시
```

## 기술 스택

| 구분 | 기술 |
| --- | --- |
| 백엔드 | FastAPI (Python) |
| 데이터베이스 | PostgreSQL + ORM (2단계에서 적용) |
| AI | 과정 제공 LLM API 서버 (내부망 전용) |
| 프론트엔드 | HTML, CSS, JavaScript (4단계에서 적용) |
| 버전 관리 | Git, GitHub |

## 폴더 구조

```
ocean_data/
├─ backend/
│  ├─ app/
│  │  ├─ main.py          # FastAPI 시작점. 라우터를 모아 앱에 연결
│  │  ├─ core/
│  │  │  ├─ config.py     # .env 값 읽기
│  │  │  ├─ database.py   # DB 연결·세션 (2단계)
│  │  │  └─ init_db.py    # 모델을 보고 테이블 만들기 + database/schema.sql 저장
│  │  ├─ models/          # ORM 모델 = 테이블 정의 (2단계, 14개)
│  │  ├─ schemas/         # API 요청·응답 모양
│  │  ├─ repositories/    # DB 조회 함수 (2단계)
│  │  ├─ services/        # 지금 값 고르기·신선도·등급·AI 브리핑 (3단계)
│  │  ├─ routers/         # API 주소 (/api/...)
│  │  │  └─ health.py     # 서버 상태 확인 API
│  │  └─ common/
│  │     ├─ ai_client.py  # AI 서버 호출 (3단계)
│  │     └─ prompt.py     # 프롬프트 만들기 (3단계)
│  ├─ collectors/         # 공공 API 수집·손질·교체 저장 (2단계, 수집기 13개 + common.py)
│  ├─ tests/
│  └─ requirements.txt
├─ database/              # 테이블 SQL(schema.sql 자동 생성), ERD (2단계)
├─ data/                  # 원본·가공 데이터 (Git 제외)
├─ frontend/              # 대시보드 (4단계)
│  ├─ index.html
│  ├─ css/
│  └─ js/
├─ docs/                  # 설계서, 운영 가이드, 트러블슈팅 보고서
├─ .env                   # 실제 비밀값 (Git 제외)
├─ .env.example           # 키 이름만 적은 견본
├─ .gitignore
└─ README.md
```

API 요청은 `routers`(주소 받기) → `services`(계산) → `repositories`(DB 조회) → `models`(테이블) 순서로 흐르고, AI 호출은 `services`에서 `common/ai_client`를 부릅니다.

## 실행 방법

```powershell
git clone https://github.com/heybluejourney/ocean_data.git
cd ocean_data
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
copy .env.example .env      # .env를 열어 값 채우기
cd backend
uvicorn app.main:app --reload
```

- API 문서(Swagger): http://localhost:8000/docs
- 상태 확인: http://localhost:8000/api/health → `{"status": "ok"}`
- AI 서버(`172.18.31.50:8001`)는 강의실 내부망에서만 접속됩니다.

## 개발 환경 세팅 과정 (Windows · VS Code)

### 0. 사전 준비

| 도구 | 비고 |
| --- | --- |
| VS Code | 확장: Python (Microsoft), Live Server |
| Python | `python --version`으로 버전 확인 |
| Git | `git --version`으로 설치 확인 |

### 1. PowerShell 실행 정책 변경

Windows 기본 설정에서는 가상환경 활성화 스크립트(`.ps1`)가 막히므로 한 번 풀어 둡니다.

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 2. 프로젝트 폴더 열기

VS Code → **File → Open Folder** → 프로젝트 폴더를 선택합니다.
상위 폴더가 아니라 **프로젝트 폴더 자체**를 열어야 가상환경·인터프리터·Git이 이 폴더 기준으로 잡힙니다.

### 3. Git 초기화와 첫 커밋

```powershell
git init
git add README.md
git commit -m "first commit"
```

### 4. 가상환경 만들기

```powershell
python -m venv .venv
.venv\Scripts\activate
```

- 터미널 앞에 `(.venv)`가 붙으면 활성화된 상태입니다.
- `Ctrl+Shift+P` → **Python: Select Interpreter** → 이 폴더의 `.venv`를 선택합니다.

### 5. GitHub 저장소 만들고 연결

1. GitHub에서 **New repository** → 이름 `ocean_data`, **Private**, README 추가는 체크하지 않음
2. 로컬 저장소와 연결

```powershell
git remote add origin https://github.com/heybluejourney/ocean_data.git
git remote -v      # 연결된 주소 확인
```

### 6. .gitignore 작성

가상환경, 비밀값, 캐시, 원본 데이터가 GitHub에 올라가지 않게 합니다.

```
.venv/
.env
__pycache__/
data/
```

```powershell
git add .gitignore
git commit -m "add gitignore"
```

### 7. 첫 push

```powershell
git branch -M main
git push -u origin main
```

`-u`로 한 번 연결해 두면 이후에는 `git push`만으로 올라갑니다.

### 8. 폴더 뼈대 만들기

```powershell
# 폴더
mkdir backend\app\core, backend\app\models, backend\app\schemas, backend\app\repositories, backend\app\services, backend\app\routers, backend\app\common, backend\collectors, backend\tests, database, data, frontend\css, frontend\js, docs

# 파이썬 패키지 표시용 __init__.py
"app","app\core","app\models","app\schemas","app\repositories","app\services","app\routers","app\common" | ForEach-Object { New-Item -ItemType File "backend\$_\__init__.py" }

# 빈 파일
New-Item -ItemType File backend\app\main.py, backend\app\core\config.py, backend\app\core\database.py, backend\app\common\ai_client.py, backend\app\common\prompt.py, frontend\index.html, .env, .env.example
```

빈 폴더는 Git에 올라가지 않고, 안에 파일이 생기면 그때 올라갑니다.

### 9. FastAPI 설치와 동작 확인

```powershell
pip install fastapi "uvicorn[standard]"
pip freeze > backend\requirements.txt
```

`backend/app/main.py`에 `/api/health` API 하나를 만들고 실행해 확인했습니다.

```powershell
cd backend
uvicorn app.main:app --reload
```

http://localhost:8000/docs 에서 `/api/health` → `{"status": "ok"}` 확인 후 커밋했습니다.

```powershell
git add .
git commit -m "프로젝트 뼈대 구성"
git push
```

### 10. 설정 파일과 라우터 분리 (1단계)

```powershell
pip install pydantic-settings
pip freeze > backend\requirements.txt
```

| 파일 | 역할 |
| --- | --- |
| `.env.example` | `DATABASE_URL`, `GEMINI_API_KEY`, 공공 API 키 등 키 이름만 기록 (값은 `.env`에만) |
| `backend/app/core/config.py` | 루트의 `.env`를 읽어 `settings` 객체로 제공 |
| `backend/app/routers/health.py` | `/api/health` API를 라우터로 분리 |
| `backend/app/main.py` | `include_router`로 라우터를 앱에 연결하는 역할만 담당 |

API가 늘어나면 `routers/`에 파일을 추가하고 `main.py`에 `include_router` 한 줄을 더합니다.

### 11. DB와 수집기 (2단계, 2026-12-11 ~ 12-15)

```powershell
pip install sqlalchemy "psycopg[binary]"
```

| 문서 | 내용 |
| --- | --- |
| [main_db_setup.md](main_db_setup.md) | DB `ocean_data`와 계정 `ocean_app` 만들기, 접속, 테이블 만들기, 수집기 실행 명령 |
| [main_db_plan.md](main_db_plan.md) | 진행 순서와 지금 상태, 테이블·수집기 목록, 다음 할 일 |
| [data_api_note.md](data_api_note.md) | 공공 API별 요청 주소, 응답 항목, 제주 지역 코드, 수집 주기 |
| [note/4-0.DB_collect.md](note/4-0.DB_collect.md) | DB를 왜 쓰는지와 수집 규칙 (식당 비유) |

```powershell
cd backend
python -m app.core.init_db          # 테이블 만들기
python -m collectors.short_forecast  # 수집기 하나 실행 (예: 기상청 단기예보)
```

## 진행 상황

- [x] 개발 환경 세팅 (가상환경, Git, GitHub 연결)
- [x] 프로젝트 폴더 뼈대 구성
- [x] 1단계 · FastAPI 백엔드와 API 구성 (진행 중: 설정·라우터 분리)
- [x] 2단계 · 데이터 수집·정제, DB 설계(ERD)와 적재·조회 (진행 중: DB·테이블 14개·수집기 13개 완료, 다음은 서버 시작 시 자동 수집)
- [ ] 3단계 · 지점별 지금 상태 계산과 LLM API 브리핑 문장 생성
- [ ] 4단계 · 대시보드 화면 구현과 문서화
- [ ] 공통 · 예외 처리와 오류 로깅

## 세팅 중 겪은 문제

| 문제 | 원인 | 해결 |
| --- | --- | --- |
| 터미널에 `(.venv)`가 켜졌는데 다른 폴더의 가상환경이었음 | VS Code가 상위 폴더를 열고 있어서 상위 폴더의 `.venv`가 자동으로 켜짐 | 프로젝트 폴더를 직접 열고 이 폴더에 `.venv`를 새로 만듦 |
| 프로젝트 안에 저장소가 하나 더 생김 | `git init`한 폴더 안에서 `git clone`을 또 실행함 | 빈 clone 폴더를 지우고 `git remote`로 연결 |
| 소스 제어에 변경 파일이 수십 개 잡힘 | `.gitignore`가 없어 `.venv` 등이 포함됨 | `.gitignore` 작성 |
| `error: remote origin already exists` | `origin`이 이미 등록되어 있었음 | `git remote -v`로 주소가 맞는지 확인하고 건너뜀 |
| push 시 `403 Permission denied` | PC에 저장소 주인과 다른 GitHub 계정 로그인이 저장되어 있었음 | 저장소 권한이 있는 계정으로 인증을 정리한 뒤 다시 push |

## 주의 사항

- `.env`(DB 비밀번호, AI 팀 토큰)는 절대 커밋하지 않습니다. 저장소를 나중에 public으로 바꾸면 커밋 기록까지 공개됩니다.
- AI 서버는 브라우저가 아니라 백엔드에서만 호출합니다.
