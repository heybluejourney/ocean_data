# ocean_data DB 구축 방법

제주 바다 대시보드(ocean_data)가 쓰는 PostgreSQL DB를 준비하는 방법입니다.
DB를 왜 쓰는지와 수집 방식은 [note/4-0.DB_collect.md](note/4-0.DB_collect.md)에, API별 요청 주소와 응답 항목은 [data_api_note.md](data_api_note.md)에 정리되어 있습니다.

## 지금 상태 (2026-12-15)

| 항목 | 값 | 상태 |
|---|---|---|
| DB 서버 | 이 PC (`localhost`, 내부망 IP `172.18.31.56`) | ✅ |
| PostgreSQL | 19, 서비스 이름 `postgresql-x64-19`, 포트 5432 | ✅ 실행 중 |
| DB 이름 | `ocean_data` (인코딩 UTF8, 소유자 `ocean_app`) | ✅ 생성함 |
| `.env`의 `DATABASE_URL` | `postgresql+psycopg://ocean_app:***@localhost:5432/ocean_data` | ✅ 바꿈 (관리자 주소는 주석 `# ADMIN_DATABASE_URL`로 남김) |
| 앱 전용 계정 | `ocean_app` (관리자 아님, `ocean_data`와 `public` 스키마의 소유자) | ✅ 만듦 (2번) |
| 테이블 | 14개 (데이터 12 + 해안 지점 목록 `coast_point` 1 + 수집 기록 `collect_log` 1), 모두 소유자 `ocean_app` | ✅ 만듦 (4번) |
| 데이터 적재 | 수집기 12개를 하나씩 실행해서 적재 (서버 시작 시 자동 수집은 아직) | ⏳ 진행 중 (5번) |
| 파이썬 DB 라이브러리 | `SQLAlchemy 2.1.10`, `psycopg 3.3.10` (+ `psycopg-binary`, `tzdata`) | ✅ 설치함 (3번) |
| `backend/app/core/database.py` | engine, SessionLocal, Base, get_db, 접속 확인 함수 | ✅ 작성함, 접속 확인 (3-3번) |

## 전체 흐름

```
1. DB 만들기              ✅ 완료
2. 앱 전용 계정 만들기     ✅ 완료 (ocean_app)
3. 파이썬에서 접속하기     ✅ 완료 (라이브러리 설치 + DATABASE_URL + database.py)
4. 테이블 만들기          ✅ 완료 (최신 데이터 테이블 12개 + 수집 기록 테이블)
5. 데이터 적재            ⏳ 수집기 12개 완료, 서버 시작 시·주기적 자동 수집은 다음 차례
```

---

## 1. DB 만들기 ✅ 완료

이 PC에서 psql로 만들었습니다. 다른 PC에서 새로 만들 때도 같은 명령을 씁니다.

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -U postgres -h localhost
```

```sql
CREATE DATABASE ocean_data ENCODING 'UTF8' TEMPLATE template0;
```

- `ENCODING 'UTF8'`: 한글(관측소 이름, 특보 제목 등)이 깨지지 않게 합니다.
- `TEMPLATE template0`: 인코딩을 지정할 때 쓰는 깨끗한 원본 틀입니다.

---

## 2. 앱 전용 계정 만들기 ✅ 완료 (2026-12-11)

지금은 관리자 계정 `postgres`로 접속하고 있습니다. `postgres`는 모든 DB를 지우거나 바꿀 수 있는 계정이라, 앱(FastAPI·collectors)이 쓰기에는 권한이 너무 큽니다.
그래서 `ocean_data`만 다룰 수 있는 전용 계정 `ocean_app`을 만들어 씁니다.

`psql -U postgres`로 접속해서 실행합니다.

```sql
-- 로그인할 수 있는 앱 전용 계정 (비밀번호는 직접 정해서 넣기)
CREATE ROLE ocean_app LOGIN PASSWORD '여기에_강한_비밀번호';

-- ocean_data DB의 주인을 ocean_app으로 바꾸기
ALTER DATABASE ocean_data OWNER TO ocean_app;

-- ocean_data 안의 public 스키마(테이블이 들어가는 기본 공간)도 넘겨주기
\c ocean_data
ALTER SCHEMA public OWNER TO ocean_app;
```

- `ROLE`: PostgreSQL에서 계정이나 그룹을 뜻합니다. `LOGIN`을 붙이면 로그인할 수 있는 계정이 됩니다.
- `OWNER`: 주인입니다. 주인은 그 DB 안에서 테이블을 만들고, 지우고, 데이터를 넣을 수 있습니다.
- 비밀번호는 `.env`에만 적고, 문서·코드·메신저 단체방에는 적지 않습니다.

이 PC에서 실제로 한 일 (2026-12-11):
- `ocean_app`의 비밀번호는 파이썬 `secrets.token_urlsafe(24)`로 무작위 생성했습니다. URL에 넣어도 안전한 문자(영문·숫자·`-`·`_`)만 쓰므로 URL 인코딩이 필요 없습니다. 생성한 값은 화면에 출력하지 않고 `.env`에 바로 넣었습니다.
- 확인 결과
  - `current_user=ocean_app`, 관리자(superuser) 아님
  - DB 소유자와 `public` 스키마 소유자 모두 `ocean_app`
  - 테이블 만들기·지우기 가능, 새 DB 만들기는 권한 없음 (의도한 대로)
- 비밀번호를 바꾸고 싶으면 관리자로 접속해 `ALTER ROLE ocean_app PASSWORD '새_비밀번호';`를 실행하고 `.env`도 같이 고칩니다.

---

## 3. 파이썬에서 접속하기 ✅ 완료 (2026-12-11)

### 3-1. 라이브러리 설치

가상환경을 켠 상태에서 설치합니다.

```powershell
pip install sqlalchemy "psycopg[binary]"
```

| 라이브러리 | 하는 일 |
|---|---|
| `sqlalchemy` | 파이썬 코드로 DB에 넣고 꺼내는 ORM (통역기) |
| `psycopg[binary]` | 파이썬이 PostgreSQL에 접속하는 드라이버. `[binary]`는 컴파일이 필요 없는 설치판 |

설치한 뒤 `backend/requirements.txt`에 버전과 함께 적습니다.

이 PC에 설치된 버전: `SQLAlchemy==2.1.10`, `psycopg==3.3.10`, `psycopg-binary==3.3.10`, `tzdata==2026.6` (tzdata는 psycopg가 윈도우에서 쓰는 시간대 정보로 함께 설치됨). 모두 requirements.txt에 추가했습니다.

### 3-2. `.env`의 `DATABASE_URL` 형식 맞추기

```
DATABASE_URL=postgresql+psycopg://ocean_app:비밀번호@localhost:5432/ocean_data
```

- **`postgresql+psycopg://`로 써야 합니다.** SQLAlchemy는 `postgresql://`만 보면 `psycopg2`라는 다른 드라이버를 찾다가 오류를 냅니다. `+psycopg`는 "psycopg(3버전) 드라이버로 접속하라"는 뜻입니다.
- 2번에서 계정을 만들기 전에는 `ocean_app` 대신 `postgres`를 써도 됩니다.
- 비밀번호에 `@ : / # %` 같은 특수문자가 있으면 URL 인코딩해서 씁니다. 예: `@` → `%40`, `#` → `%23`

### 3-3. 접속 확인

```powershell
& "C:\Program Files\PostgreSQL\19\bin\psql.exe" -h localhost -U ocean_app -d ocean_data -c "select current_database(), current_user;"
```

`ocean_data | ocean_app`이 나오면 성공입니다.

파이썬 쪽은 `backend` 폴더에서 `database.py`를 직접 실행해 확인합니다.

```powershell
cd backend
python -m app.core.database
```

결과 (2026-12-11):

```
{'database': 'ocean_data', 'user': 'ocean_app', 'server': 'PostgreSQL 19.0 on x86_64-windows'}
```

`database.py`가 만드는 것:

| 이름 | 하는 일 | 쓰는 곳 |
|---|---|---|
| `engine` | DB 연결을 맺고 연결 풀로 재사용 (`pool_pre_ping=True`로 끊긴 연결 자동 확인) | 모든 DB 작업 |
| `SessionLocal` | 세션(작업 한 묶음, commit/rollback 단위)을 만드는 공장 | collectors (성공했을 때만 commit) |
| `Base` | 모든 ORM 모델의 부모 클래스 | `models/` |
| `get_db()` | 요청마다 세션을 빌려주고 끝나면 닫음 | 라우터의 `Depends(get_db)` |
| `check_connection()` | 접속한 DB 이름, 계정, 서버 버전 확인 (비밀번호는 안 돌려줌) | 접속 확인 |

---

## 4. 테이블 만들기 ✅ 완료 (2026-12-11 ~ 12-15)

ocean_data는 **최신 데이터만 보관하는 캐시**라서 테이블 구조가 단순합니다.

| 종류 | 무엇을 담나 | 예 |
|---|---|---|
| API별 최신 데이터 테이블 | 마지막으로 받은 데이터. 새로 받으면 교체 | 조위 관측, 조석예보, ROMS, 단기·중기예보, 특보, CCTV, 해·달 출몰 |
| 수집 기록 테이블 | API마다 마지막 성공 시각, 마지막 시도 시각, 결과(오류 메시지) | 대시보드의 "언제 받은 데이터인지" 표시에 사용 |

- 테이블 정의 SQL은 `database/` 폴더에, ORM 모델은 `backend/app/models/`에 둡니다.
- 모든 데이터 테이블에는 **수집 시각 열**을 넣습니다. 오래된 데이터를 "최신 아님"으로 표시할 때 씁니다.
- 테이블별 열 이름과 자료형은 API 응답 항목([data_api_note.md](data_api_note.md) 2장)을 보고 정합니다.

### 테이블 만드는 방법

모델을 만들거나 고친 뒤 `backend` 폴더에서 실행합니다.

```powershell
cd backend
python -m app.core.init_db
```

- `models/`를 보고 **아직 없는 테이블만** 만듭니다. 이미 있는 테이블은 열을 바꿔도 반영되지 않습니다.
  - 열을 바꿨다면 그 테이블을 지우고(`DROP TABLE 테이블이름;`) 다시 실행합니다. 캐시라서 수집기를 다시 돌리면 데이터가 돌아옵니다.
- 만든 테이블의 CREATE TABLE SQL을 [database/schema.sql](database/schema.sql)에 저장합니다. 직접 고치지 않습니다.

### 만든 테이블 (14개)

| 테이블 | 모델 파일 | 1행의 뜻 | 기본키 |
|---|---|---|---|
| `jeju_cctv` | `cctv.py` | CCTV 1대 | CCTV 코드 (`dataCd`) |
| `tide_observation` | `tide_observation.py` | 관측소 × 관측 시각 | `obs_code`, 관측 시각 |
| `tide_forecast` | `tide_forecast.py` | 관측소 × 만조·간조 시각 | `obs_code`, `predicted_at` |
| `coast_point` | `coast_point.py` | 해안 지점 1곳 (CCTV 19 + 해수욕장 5) | `point_id` (`cctv_51`, `beach_표선` …) |
| `tidebed_prediction` | `tidebed.py` | 지점 × 예측 시각 | `point_id`, 예측 시각 |
| `roms_forecast` | `roms.py` | 격자점 × 예측 시각 | 예측 시각, 위도, 경도 |
| `short_forecast` | `short_forecast.py` | 격자 × 예보 시각 × 항목(TMP 등) | `nx`, `ny`, `forecast_at`, `category` |
| `mid_sea_forecast` | `mid_sea_forecast.py` | 해역 × 날짜 × 시간대(am·pm·day) | `reg_id`, `forecast_date`, `period` |
| `mid_temperature` | `mid_temperature.py` | 지역 × 날짜 | `reg_id`, `forecast_date` |
| `weather_warning` | `weather_warning.py` | 특보 발표 1건 | `stn_id`, `issued_at`, `tm_seq` |
| `typhoon_info` | `typhoon.py` | 태풍정보 발표 1건 (원본은 `raw` JSONB) | `id` (자동 번호) |
| `sun_moon` | `sun_moon.py` | 지역 × 날짜 | `location`, `loc_date` |
| `lunar_calendar` | `lunar_calendar.py` | 양력 날짜 1개 | `sol_date` |
| `collect_log` | `collect_log.py` | API 1개의 마지막 수집 결과 | `api_name` |

- 중기예보는 API가 날짜를 열 이름에 넣어 주는 가로 형식(`wf5Am`, `taMin5` …)이라, 저장할 때 날짜별 행으로 펼쳤습니다.
- 모든 데이터 테이블에 `collected_at`(수집 시각)이 있고, 예보 테이블에는 발표 시각(`base_at`, `issued_at`)도 있습니다.

---

## 5. 데이터 적재

`backend/collectors/`가 공공 API에서 받아 테이블에 넣습니다. 자세한 규칙은 [note/4-0.DB_collect.md](note/4-0.DB_collect.md) 3장에 있습니다.

- **언제**: 서버(FastAPI)를 켤 때 한 번, 켜져 있는 동안 API마다 정한 간격으로 넣습니다. 서버가 꺼져 있으면 수집하지 않습니다.
- **어떻게**: 새 데이터를 받는 데 성공했을 때만 한 트랜잭션으로 지우고 넣습니다. 실패하면 기존 데이터를 그대로 둡니다.
- **과거 데이터는 넣지 않습니다.** 대시보드는 지금 상태만 보여 줍니다.

지금은 수집기를 하나씩 직접 실행합니다. (서버 시작 시 자동 수집은 [main_db_plan.md](main_db_plan.md) ⑤번에서 만들 예정)

```powershell
cd backend
python -m collectors.cctv              # 제주시 CCTV
python -m collectors.tide_observation  # 조위관측소 관측값
python -m collectors.tide_forecast     # 조석예보 만조·간조
python -m collectors.coast_point       # 해안 지점 목록 (CCTV 다음에 실행. 바뀐 지점만 INSERT·UPDATE·DELETE)
python -m collectors.tidebed           # TideBED 예측 조위 (coast_point 24곳)
python -m collectors.roms              # ROMS 예측 수온·해류 (coast_point 24곳 주변, 약 44번 호출)
python -m collectors.short_forecast    # 기상청 단기예보
python -m collectors.mid_sea_forecast  # 기상청 중기해상예보
python -m collectors.mid_temperature   # 기상청 중기기온예보
python -m collectors.weather_warning   # 기상청 기상특보
python -m collectors.typhoon           # 기상청 태풍정보 (태풍이 없으면 0행이 정상)
python -m collectors.sun_moon          # 천문연구원 해·달 출몰
python -m collectors.lunar_calendar    # 천문연구원 음양력
```

수집 결과는 `collect_log`에서 확인합니다.

```sql
SELECT api_name, last_status, last_row_count, last_success_at, last_error
FROM collect_log ORDER BY api_name;
```

---

## 팀원이 이 DB에 접속하려면 (필요할 때만)

같은 내부망(`172.18.31.x`)의 다른 PC에서 이 PC의 `ocean_data`에 접속해야 할 때만 설정합니다. 혼자 쓸 때는 필요 없습니다.

1. **외부 접속 받기**: `C:\Program Files\PostgreSQL\19\data\postgresql.conf`에서 `listen_addresses = '*'`로 바꿉니다.
2. **허용할 IP 적기**: 같은 폴더의 `pg_hba.conf` 맨 아래에 팀원 PC의 IP를 한 줄씩 적습니다.
   ```conf
   # TYPE  DATABASE    USER       ADDRESS            METHOD
   host    ocean_data  ocean_app  172.18.31.57/32    scram-sha-256
   ```
   - 내부망 대역 전체(`172.18.31.0/24`)를 열면 같은 강의실의 다른 팀 PC도 들어옵니다. 그래서 팀원 IP만 적습니다. IP는 각자 `ipconfig`로 확인합니다.
3. **서비스 재시작** (관리자 PowerShell): `Restart-Service postgresql-x64-19`
4. **방화벽 열기** (관리자 PowerShell)
   ```powershell
   New-NetFirewallRule -DisplayName 'PostgreSQL 5432 (ocean_data)' `
     -Direction Inbound -Protocol TCP -LocalPort 5432 `
     -RemoteAddress 172.18.31.57 -Action Allow -Profile Any
   ```
5. **팀원 `.env`**: `DATABASE_URL=postgresql+psycopg://ocean_app:비밀번호@172.18.31.56:5432/ocean_data`

주의할 점:
- 이 PC가 꺼지거나 IP가 바뀌면 팀원은 접속할 수 없습니다.
- 수집기(collectors)는 **한 PC에서만** 돌립니다. 여러 PC에서 동시에 돌리면 같은 API를 여러 번 불러 호출 한도를 빨리 씁니다.

---

## 백업과 복구

적재 데이터는 공공 API에서 언제든 다시 받을 수 있어서, 매일 백업할 필요는 없습니다. 테이블 구조를 크게 바꾸기 전에만 떠 둡니다.

```powershell
& "C:\Program Files\PostgreSQL\19\bin\pg_dump.exe" -U postgres -Fc ocean_data -f ocean_data_YYYYMMDD.dump
& "C:\Program Files\PostgreSQL\19\bin\pg_restore.exe" -U postgres -d ocean_data --clean ocean_data_YYYYMMDD.dump   # 복구
```

- 덤프 파일은 `data/` 폴더처럼 Git에서 제외된 곳에 둡니다.

---

## 접속이 안 될 때

| 증상 | 원인 | 확인할 곳 |
|---|---|---|
| `Can't load plugin: sqlalchemy.dialects:postgresql.psycopg2` 또는 `No module named 'psycopg2'` | `DATABASE_URL`이 `postgresql://`로 시작함 | 3-2번: `postgresql+psycopg://`로 바꾸기 |
| `No module named 'psycopg'` | 드라이버 미설치 또는 가상환경이 꺼져 있음 | 3-1번 설치, `.venv` 켜기 |
| `password authentication failed` | 계정 이름이나 비밀번호가 틀림 | `.env`의 `DATABASE_URL`, 특수문자 URL 인코딩 |
| `database "ocean_data" does not exist` | DB 이름 오타, 또는 아직 만들지 않음 | 1번 |
| `permission denied for schema public` | `ocean_app`에 스키마 권한이 없음 | 2번 `ALTER SCHEMA public OWNER TO ocean_app` |
| `Connection refused` | PostgreSQL 서비스가 꺼져 있음 | `Get-Service postgresql-x64-19` |
| 다른 PC에서 `Connection timed out` | 방화벽, `listen_addresses` 설정 | "팀원이 이 DB에 접속하려면" 1~4번 |
| `.env`를 고쳤는데 그대로 | 앞에 `DATABASE_URL=`이 두 번 들어감 등 오타 | `.env` 줄 확인, 서버 재시작 |
