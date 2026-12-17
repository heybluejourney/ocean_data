# FastAPI 서버 골격 설계


핵심 원칙은 **공통 부품은 먼저 완성해 두고, 주제별 기능은 정해진 자리에 채워 넣는 구조**입니다.

> **2026-12-16 업데이트**: 처음(12-11)에는 설계안이었고, 지금은 **실제로 만든 코드 기준**으로 고쳤습니다.
> 이 프로젝트는 기간 집계·분석 대시보드가 아니라 **실시간 기상·해양 현황 대시보드**라서, 참고한 골격과 달라진 부분이 있습니다. (7장)
> **2026-12-17 업데이트**: AI 토큰·호출 한도(2-9)와 pytest 테스트(2-10)를 더했습니다. 계획한 단계는 모두 끝났습니다.
> 식당 비유로 읽고 싶으면 [note/0.system.md](note/0.system.md)를 보세요.

---

## 1. 폴더 구조

✅ 만듦 

```
backend/
├── app/
│   ├── main.py              ✅ 서버 진입점: 앱 생성, 라우터 등록, 서버 켜질 때 수집 시작(lifespan)
│   ├── core/                설정과 DB 연결
│   │   ├── config.py          ✅ 루트 .env를 읽어 settings 객체 하나로 모음
│   │   ├── database.py        ✅ engine, SessionLocal(세션 공장), Base, get_db()
│   │   └── init_db.py         ✅ models/ 를 보고 테이블 만들기 + database/schema.sql 기록
│   ├── common/              AI 관련 공통 부품
│   │   ├── ai_client.py       ✅ Google Gemini 호출 (urllib), 실패는 AIError 하나로, 오늘 사용량 장부
│   │   └── prompt.py          ✅ 브리핑 대본 만들기 + AI 답 검사
│   ├── models/              ✅ ORM 모델 14개 (테이블 = 클래스)
│   ├── schemas/             ✅ API 응답 모양 (Pydantic): status.py(현황판 3개), health.py(점검표)
│   ├── repositories/        ✅ DB 조회 함수 7개 파일 (select() 만)
│   ├── services/            ✅ 지금 상태 만들기, 등급 규칙, 특보 해석, AI 브리핑, 점검표
│   │   ├── status.py
│   │   ├── warning.py
│   │   ├── briefing.py
│   │   └── health.py
│   └── routers/             API 주소 (/api/...)
│       ├── health.py          ✅ GET /api/health (백엔드·DB·AI 점검표)
│       └── status.py          ✅ GET /api/status, /api/spots, /api/warnings
├── collectors/              ✅ 공공 API 수집기 13개 + common.py(공통 규칙) + startup.py(서버 시작 수집)
├── tests/                   ✅ pytest 196개 (conftest.py + 테스트 파일 10개)
└── pytest.ini               ✅ pytest 설정 (테스트 폴더, db 표시)
frontend/                    ✅ 현황판 화면: index.html, css/style.css, js/api.js(주문), js/app.js(그리기)
```

| 계층 | 하는 일 | 하지 않는 일 |
| --- | --- | --- |
| routers | 요청 파라미터 받기, DB 세션 받기(`Depends(get_db)`), 응답·상태 코드 돌려주기 | 계산, SQL |
| services | 지금 값 골라 담기, 신선도 확인, 등급 정하기, AI 브리핑 조립 | SQL 직접 작성 |
| repositories | DB 조회 (읽기만) | 비즈니스 계산·해석 |
| collectors | 공공 API 수집 → 정제 → DB 저장, `collect_log` 기록 | API 요청 처리 |
| common | AI 부품 (모든 기능이 같이 씀) | 주제별 로직 |

---

## 2. 파일별 동작

### 2-1. [main.py](backend/app/main.py)
- `FastAPI(title=..., lifespan=lifespan)`로 앱을 만들고 `include_router`로 라우터 2개(`health`, `status`)를 연결합니다.
- **`lifespan`**: 서버가 켜질 때 `collectors/startup.py`의 수집을 **백그라운드 스레드**로 시작하고 바로 요청을 받습니다. (수집이 몇 분 걸려도 서버는 바로 뜸)
  - `.env`에 `COLLECT_ON_STARTUP=false`를 쓰면 수집하지 않습니다.
- 실행: `backend` 폴더에서 `uvicorn app.main:app --reload` → Swagger `http://localhost:8000/docs`
- **화면도 같이 열어 줍니다**: `app.mount("/", StaticFiles(directory=frontend, html=True))` → `http://localhost:8000`이 현황판. 화면과 API 주소가 같아 CORS가 필요 없어요.
  - mount 는 반드시 `include_router` 뒤에. `/`는 모든 주소를 받아서 앞에 두면 `/api/...`까지 가로챕니다.
- **CORS**: Live Server(5500)로 화면을 열 때를 위해 `http://localhost:5500`, `http://127.0.0.1:5500`의 GET 요청을 허가합니다.

### 2-2. [core/config.py](backend/app/core/config.py)
- 프로젝트 루트의 `.env`를 읽어 `settings` 객체에 담습니다. (`pydantic-settings`)
- 다른 코드는 `os.getenv`를 쓰지 않고 `from app.core.config import settings`로 가져다 씁니다.

| 항목 | 용도 |
| --- | --- |
| `database_url` | PostgreSQL 주소 (`postgresql+psycopg://ocean_app:...@localhost:5432/ocean_data`) |
| `data_go_kr_api_key`, `kma_apihub_key` | 공공데이터포털·기상청 API허브 인증키 |
| `gemini_api_key`, `gemini_model` | Google AI Studio(Gemini) 키와 모델. 모델이 비어 있으면 `gemini-3.5-flash-lite` |
| `ai_timeout` | AI 응답을 기다리는 최대 시간 (기본 15초) |
| `ai_max_output_tokens` | 답 1번의 최대 길이 (기본 300토큰) |
| `ai_daily_calls_per_spot` | 지점 1곳의 하루 호출 횟수 (기본 2번) |
| `ai_daily_call_limit`, `ai_daily_token_limit` | 서버 전체 하루 호출 횟수(기본 50)·토큰 수(기본 100,000). 0이면 제한 없음 |
| `collect_on_startup` | 서버 시작 때 수집할지 (기본 `True`) |

- ⬜ 필요해지면 추가: `cors_origins`

### 2-3. [core/database.py](backend/app/core/database.py)
ORM 세션 **한 가지 방식**만 씁니다. (처음 설계의 psycopg 커넥션 `get_conn`은 만들지 않음 → 7장)

| 이름 | 하는 일 |
| --- | --- |
| `engine` | DB 연결과 연결 풀. `pool_pre_ping=True`로 끊긴 연결을 미리 걸러 냄 |
| `SessionLocal` | 세션 공장. 수집기는 `with SessionLocal() as s:`로 직접 씀 |
| `Base` | 모든 모델의 부모 클래스 |
| `get_db()` | 라우터용. 요청마다 세션을 빌려주고 끝나면 `close` |
| `check_connection()` | `python -m app.core.database`로 접속 확인 (비밀번호는 출력 안 함) |

- engine 은 처음 쿼리할 때 접속하므로 **DB가 꺼져 있어도 서버는 뜹니다.** DB를 쓰는 API만 오류가 납니다.

### 2-4. models/ 와 [core/init_db.py](backend/app/core/init_db.py)
- **이 프로젝트는 모델이 테이블을 만듭니다.** `python -m app.core.init_db` → `Base.metadata.create_all()`로 없는 테이블만 만들고, 실제 SQL을 `database/schema.sql`에 기록합니다.
- 테이블 14개: `jeju_cctv`, `coast_point`, `collect_log`, `tide_observation`, `tide_forecast`, `tidebed_prediction`, `roms_forecast`, `short_forecast`, `mid_sea_forecast`, `mid_temperature`, `weather_warning`, `typhoon_info`, `sun_moon`, `lunar_calendar`
- 외래키·`relationship`은 쓰지 않습니다. 수집기가 테이블마다 "통째로 지우고 다시 넣기"를 하므로, 테이블끼리 묶으면 교체가 막히기 때문입니다.

### 2-5. collectors/ (DB 채우기)
- 수집기 하나 = API 하나 = 테이블 하나. 모두 [common.py](backend/collectors/common.py)의 `run_collector()`를 써서 **성공했을 때만 한 트랜잭션으로 교체**하고 `collect_log`에 결과를 남깁니다.
- [startup.py](backend/collectors/startup.py): 서버가 켜질 때 `collect_log.last_success_at`을 보고 **오래된 것만** 순서대로 수집합니다. (하루 1번 API는 오늘 받았으면 건너뜀, 1시간·3시간·12시간 주기 API는 그 시간 안이면 건너뜀)
  - `python -m collectors.startup --dry-run` : 무엇을 수집할지 목록만
  - `python -m collectors.startup --force` : 신선도 무시하고 전부 (호출 한도 주의)

### 2-6. repositories/ (DB 꺼내기)
모든 함수는 첫 인자로 `db`(세션)를 받고, "지금"이 필요하면 `now`를 인자로 받습니다. (테스트 때 과거 시각을 넣을 수 있게)

| 파일 | 주요 함수 | 테이블 |
| --- | --- | --- |
| `point_repo` | `find_all`, `find_by_name`, `find_by_id` | `coast_point` |
| `roms_repo` | `find_now(db, lat, lon, now)` 가장 가까운 격자·시각 | `roms_forecast` |
| `forecast_repo` | `find_now`, `find_now_many(db, area_name, now)` | `short_forecast` |
| `tide_repo` | `find_next`, `find_nearest_station`, `find_point_now` | `tide_forecast`, `tidebed_prediction` |
| `observation_repo` | `find_latest(db, obs_code)` | `tide_observation` |
| `warning_repo` | `find_recent`, `find_recent_typhoons` | `weather_warning`, `typhoon_info` |
| `log_repo` | `find_all`, `find_one` | `collect_log` |

- `python -m app.repositories 애월` : 서버 없이 실제 DB에서 꺼내 보기

### 2-7. services/ (지금 상태 만들기)
- [status.py](backend/app/services/status.py)
  - `get_spot_status(db, spot)` : 지점 하나의 지금 상태. 없는 지점이면 `None`
  - `get_all_spots(db)` : 24곳 요약 (특보·장부·단기예보는 한 번만 꺼내서 같이 씀)
  - `get_warning_status(db)` : 지금 살아 있는 특보 + 최근 태풍
  - `calc_level` : 등급 규칙 (금지 → 위험 → 좋음 → 현장확인필요 순서로 검사)
  - `build_freshness` : API별 "최신 아님"(`stale`) 판단 (단기예보 6시간, 특보 3시간, ROMS·TideBED·조석 26시간)
  - `default_briefing` : AI 대신 쓰는 기본 안내 문장
- [warning.py](backend/app/services/warning.py) : 특보 **발표 이력**(발표·변경·해제)을 오래된 순으로 읽어 지금 살아 있는 특보를 계산

### 2-8. routers/

| 주소 | 응답 | 오류 |
| --- | --- | --- |
| `GET /api/health` | `status`(DB 정상이면 ok, 아니면 degraded), `db`(실제 접속), `ai`(키 유무·모델·마지막 호출 결과·오늘 사용량과 한도) | DB가 꺼져도 200 |
| `GET /api/status?spot=애월` | 수온(예측)·파고·풍속·풍향·기온·하늘·강수·조위·다음 만조/간조·특보·등급·신선도·브리핑 | 없는 지점 404, spot 빠짐 422 |
| `GET /api/spots` | 24곳의 이름·좌표·등급·수온·파고·풍속·stale | |
| `GET /api/warnings` | 살아 있는 특보 목록, 가장 최근 발표 원문, 태풍정보 | |

- **응답 모델 (12-17)**: 주소마다 `response_model`을 붙였습니다. (`/api/status` → `SpotStatus`, `/api/spots` → `list[SpotSummary]`, `/api/warnings` → `WarningStatus`, `/api/health` → `Health`, 모두 [schemas/](backend/app/schemas/)에 있음, 설명: [note/8.schemas.md](note/8.schemas.md))
  - 서비스는 지금처럼 dict를 돌려주고, FastAPI가 그 dict를 응답 모델로 검사한 뒤 모델에 있는 칸만 내보냅니다.
  - 붙이기 전후의 JSON을 비교해 보니 같았고, 달라진 곳은 `/api/health`의 `db`에 `"error": null` 칸이 늘 있게 된 것 하나뿐입니다.
  - 서비스에 새 값을 넣고 모델을 안 고치면 그 값이 조용히 빠지므로, `tests/test_schemas.py`가 "서비스의 키 = 모델의 칸"을 확인합니다.

### 2-9. AI 브리핑: common/ + services/briefing.py (12-16)
AI 브리핑은 개인 계정의 **Google AI Studio(Gemini) 무료 등급** 키로 부릅니다. (결제를 연결하지 않은 프로젝트의 키 → 한도를 넘으면 요금이 아니라 429 거절)

| 파일 | 하는 일 |
| --- | --- |
| [common/ai_client.py](backend/app/common/ai_client.py) | `POST .../v1beta/models/{모델}:generateContent`, 키는 `x-goog-api-key` 헤더로. 키 없음·시간 초과·429·503·빈 응답·잘린 답을 모두 `AIError`로. 보내기 전에 멈춘 실패(키 없음, 하루 한도 소진)는 자식 예외 `AINotSent` |
| [common/prompt.py](backend/app/common/prompt.py) | `build_briefing_prompt`: 지금 값 + 등급(+뜻) → "이 값만 써서 2~3문장, 등급 그대로" 대본. `clean_briefing`: 마크다운 지우기, **답에 등급 글자가 없으면 불합격** |
| [services/briefing.py](backend/app/services/briefing.py) | `get_briefing`: 저장해 둔 문장 → AI → 기본 문장 순서. 절대 예외를 올리지 않음 |

- **판단은 코드, 문장은 AI**: 등급은 `calc_level`이 정하고, AI 답에 그 등급이 그대로 없으면 버리고 기본 문장을 씁니다.
- **재료가 바뀔 때만 호출**: 등급·파고·풍속·특보 등 재료 묶음이 같으면 저장한 문장을 그대로 씁니다(메모리, 서버 재시작 시 비워짐). AI가 실패하면 5분 동안은 다시 부르지 않습니다.
- `/api/status`(지점 하나)에서만 AI를 부르고, `/api/spots`(24곳)에서는 부르지 않습니다.
- 응답의 `briefing_source`로 `"AI"` / `"기본 문장"`을 구분합니다.
- 모델은 12-16에 시험해서 골랐습니다: `gemini-3.5-flash-lite` 2~3초 정상, `gemini-3.8-flash`는 503·시간 초과, `gemini-flash-latest`는 시간 초과.
- **토큰·호출 한도 (12-17)**: 무료 한도를 지키려고 서버가 스스로 멈춥니다. 한도에 걸리면 AI 대신 기본 문장을 씁니다.
  - 답 1번 길이 `maxOutputTokens` = `AI_MAX_OUTPUT_TOKENS`. 이 길이에서 잘린 답(`finishReason: MAX_TOKENS`)은 화면에 쓰지 않습니다.
  - 지점 1곳 하루 2번 (`briefing.py`). Gemini에 실제로 요청이 간 호출만 셉니다. `AINotSent`면 센 횟수를 되돌립니다.
  - 서버 전체 하루 호출·토큰 (`ai_client.py`). 응답의 `usageMetadata`로 토큰을 셉니다.
  - 사용량은 메모리에만 있어서 서버를 다시 켜면 0부터 셉니다. `/api/health`의 `ai.usage_today`, `ai.spot_calls_today`로 봅니다.

### 2-10. tests/ (12-17)
`backend` 폴더에서 `pytest`(전체 196개) 또는 `pytest -m "not db"`(DB 없이 173개)로 돌립니다. 자세한 내용은 [note/7.test.md](note/7.test.md).

- **인터넷 호출 금지**: [conftest.py](backend/tests/conftest.py)가 모든 테스트에서 `urllib.request.urlopen`을 막고, 필요한 테스트만 가짜 Gemini·가짜 공공 API 응답을 끼웁니다.
- **설정 고정**: `.env` 값과 상관없이 테스트마다 키·한도를 같은 값으로 둡니다.
- **DB는 바꾸지 않음**: DB 테스트(`@pytest.mark.db`)는 읽기만 하거나, `join_transaction_mode="create_savepoint"` 세션으로 수집기를 돌리고 끝에서 rollback 합니다. DB가 꺼져 있으면 건너뜁니다(skip).
- API는 FastAPI `TestClient`로 부릅니다. `with` 없이 만들어서 lifespan(서버 시작 수집)이 돌지 않습니다.

---

## 3. 요청 하나가 처리되는 흐름

```
브라우저 GET /api/status?spot=애월
  → routers/status.py        spot 받기, Depends(get_db)로 DB 세션 받기
  → services/status.py       get_spot_status()
      → repositories/          point_repo.find_by_name      → 좌표·행정시
                               roms_repo.find_now           → 수온 (예측)
                               forecast_repo.find_now_many  → 파고·풍속·기온 …
                               tide_repo.find_point_now / find_next → 조위·다음 만조·간조
                               warning_repo.find_recent     → 특보 이력
                               log_repo.find_all            → 마지막 수집 시각
      → services/warning.py    active_warnings()  이력 → 지금 특보
      → calc_level()           등급 (규칙)
      → services/briefing.py   get_briefing()  저장한 문장 → AI(Gemini) → 실패하면 default_briefing()
  ← JSON  {"spot": "애월", "level": "현장확인필요", "water_temp": 17.27, ..., "stale": true, "briefing": "..."}
```

데이터는 손님 요청과 별개로 **서버가 켜질 때** `collectors/startup.py`가 채웁니다.

---

## 4. 현재 상태 (2026-12-17 기준)

| 파일 | 현재 | 남은 일 |
| --- | --- | --- |
| main.py | 라우터 2개, lifespan(서버 시작 수집), CORS, frontend 마운트 | |
| core/config.py | DB·Gemini·API 키·수집 설정 | 필요하면 `cors_origins` |
| core/database.py | engine, SessionLocal, Base, get_db | |
| models/ | 14개 | |
| collectors/ | 수집기 13개 + startup | |
| repositories/ | 7개 파일 | |
| services/ | status.py, warning.py, briefing.py, health.py | |
| routers/ | health(점검표), status | |
| common/ai_client.py, prompt.py | Gemini 호출·사용량 장부·한도, 브리핑 대본·검사 | |
| schemas/ | 응답 모델 4개 (`SpotStatus`, `SpotSummary`, `WarningStatus`, `Health`) | |
| tests/ | pytest 196개 (DB 없이 173개 + DB 23개) | |
| frontend/ | 현황판: 특보 띠, 지점 카드 24개, 상세·AI 브리핑, 5분 자동 갱신 | |

## 5. 남은 순서

1. ~~AI 브리핑~~ ✅ 12-16 (Gemini)
2. ~~`/api/health`에서 DB·AI 상태까지 확인~~ ✅ 12-16 (AI는 실제 호출 없이 키·마지막 브리핑 결과만)
3. ~~`tests/` : 규칙(`calc_level`), 특보 해석(`active_warnings`), 브리핑 검사(`clean_briefing`)부터 pytest로~~ ✅ 12-17 (수집기·AI 한도·API까지 147개)
4. ~~`main.py`에 CORS, `frontend/` 정적 서빙 추가 → 4단계 화면~~ ✅ 12-16
5. ~~AI 토큰·호출 한도~~ ✅ 12-17

6. ~~`schemas/` 응답 모델~~ ✅ 12-17

계획한 순서는 모두 끝났습니다. 남은 것은 선택 사항인 `cors_origins` 설정입니다.

## 6. 라이브러리

설치된 것 ([backend/requirements.txt](backend/requirements.txt))

| 라이브러리 | 버전 | 역할 |
| --- | --- | --- |
| fastapi | 0.167.0 | 웹 API 서버 |
| uvicorn | 0.56.0 | FastAPI 실행 서버 |
| pydantic-settings | 2.16.4 | `.env` → `settings` |
| SQLAlchemy | 2.1.10 | ORM: 모델·세션·`select()` |
| psycopg[binary] | 3.3.10 | PostgreSQL 드라이버 |
| pytest | 9.2.0 | 테스트 실행기 (개발용) |
| httpx | 0.29.0 | FastAPI `TestClient`가 안에서 씀 (개발용) |

공공 API 호출과 Gemini 호출 모두 기본 내장 모듈 `urllib`로 해서 따로 설치하지 않았습니다.

구글 공식 SDK(`pip install google-genai`)도 있지만, 요청 하나만 보내면 돼서 쓰지 않았습니다.

---

## 7. 처음 설계(12-11)에서 바뀐 점

| 처음 설계 | 지금 | 이유 |
| --- | --- | --- |
| 테이블은 `database/` 마이그레이션 SQL이 만들고, `create_all()`은 안 씀 | 모델 → `init_db.py`의 `create_all()`로 만들고 SQL은 `schema.sql`에 기록 | 이미 있는 DB가 아니라 처음부터 만드는 DB라서 모델 한 곳에서 관리 |
| DB 연결 두 방식 (`get_session` + psycopg `get_conn`) | ORM 세션 하나 (`get_db`) | 조회가 단순해서 SQL 문자열 방식이 필요 없었음 |
| lifespan에서 DB 풀 열고 닫기 | lifespan에서 **서버 시작 수집** | 풀은 engine 이 알아서 관리. 대신 "서버 켜질 때 최신 데이터로" 가 필요했음 |
| `models/base.py` | `Base`는 `core/database.py`에 | engine·세션과 같은 곳에서 import 하도록 한 파일에 모음 |
| `relationship(lazy="raise")` | 외래키·관계 없음 | 수집기가 테이블을 통째로 교체하므로 |
| 주제별 API 4개 `/options`, `/summary`, `/insight`, `/chat` | `/status`, `/spots`, `/warnings` | 기간 필터·집계(분석)가 아니라 "지금 상태" 현황판이라서 |
| `common/insight.py`, `chat.py` (분석 인사이트·질문하기) | 지점 브리핑 한 가지 (`prompt.py`) | AI는 숫자·등급을 2~3문장으로 옮기는 일만 함 |
| `schemas/common.py`의 `CamelModel` (camelCase 응답) | 기본 `BaseModel`, snake_case 응답 | 12-16 결정: 응답은 snake_case 로 통일 (파이썬 이름 = JSON 이름이라 변환이 필요 없음) |
| AI 실패 → 502 | AI 실패 → 200 + 기본 문장 | 숫자·등급은 멀쩡하니 화면은 떠야 함 |
