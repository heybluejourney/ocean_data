# =============================================================================
# collectors/startup.py : 서버가 켜질 때 수집기 전체를 한 번 돌리기
# -----------------------------------------------------------------------------
# - 왜 필요한가?
#   이 대시보드는 서버를 매일 켜 두지 않습니다. cron 같은 "매일 몇 시" 예약 수집도 쓰지 않습니다.
#   대신 "서버를 켜는 순간" 오래된 데이터만 새로 받아서 실시간 현황을 최신으로 맞춥니다.
#   → 서버를 켜지 않으면 수집도 하지 않습니다. (DB 에는 마지막으로 받은 데이터가 그대로 남음)
#
# - 호출 한도를 아끼는 장치: "신선도 검사"
#   collect_log.last_success_at(마지막 성공 시각)을 보고, 아직 신선하면 그 수집기는 건너뜁니다.
#     · 하루 1번 받는 API     → 오늘(한국 날짜) 이미 성공했으면 건너뜀
#     · 1시간마다 받는 API    → 마지막 성공이 1시간 안이면 건너뜀
#   그래서 uvicorn --reload 로 코드를 저장할 때마다 서버가 다시 켜져도, API 를 다시 부르지 않습니다.
#
# - 실행 순서가 정해져 있습니다.
#     cctv → coast_point → tidebed·roms
#     (coast_point 는 jeju_cctv 를 읽고, tidebed·roms 는 coast_point 를 읽기 때문)
#   앞 수집기가 실패해도 다음 수집기는 계속 돌립니다. (각자 기존 데이터를 지키므로 안전)
#
# - 실행 방법
#     1) 서버를 켜면 자동으로 (app/main.py 의 lifespan 에서 백그라운드로 호출)
#     2) 직접 실행 (backend 폴더에서)
#          python -m collectors.startup             → 오래된 것만 수집 (서버 켤 때와 같음)
#          python -m collectors.startup --dry-run   → 무엇을 수집할지 목록만 출력 (API 호출 없음)
#          python -m collectors.startup --force     → 신선도 무시하고 전부 수집 (호출 한도 주의!)
#
# [외부 라이브러리] 설치: pip install sqlalchemy
#   - SQLAlchemy 2.1.10 : select() 로 collect_log 읽기
# =============================================================================

# --- 기본 내장 모듈 ---
import sys        # sys.argv : 명령줄에서 받은 값 목록 (--dry-run, --force 확인용)
import threading  # threading.Lock : 수집이 동시에 두 번 돌지 않게 막는 자물쇠
from dataclasses import dataclass  # 값만 담는 작은 클래스를 짧게 만드는 도구
from datetime import datetime, timedelta
from typing import Callable  # Callable : "호출할 수 있는 것(함수)"이라는 자료형 표시

# --- 외부 라이브러리 ---
from sqlalchemy import select

# --- 우리 프로젝트 모듈 ---
from app.core.database import SessionLocal
from app.models import CollectLog
from collectors import (
    cctv, coast_point, lunar_calendar, mid_sea_forecast, mid_temperature, roms, short_forecast,
    sun_moon, tide_forecast, tide_observation, tidebed, typhoon, weather_warning,
)
from collectors.common import now_kst

# "하루 1번" 수집기를 나타내는 표시. timedelta 대신 이 값을 넣으면 "오늘 이미 받았나"로 검사합니다.
DAILY = "daily"


# @dataclass : __init__ 등을 자동으로 만들어 주는 장식자(데코레이터).
#   frozen=True → 만든 뒤에는 값을 바꿀 수 없음 (설정표라서 실수로 바뀌지 않게)
@dataclass(frozen=True)
class Job:
    """수집기 하나의 설정: 이름, 실행 함수, 얼마나 지나면 다시 받을지."""

    api_name: str                  # collect_log 의 api_name 과 같은 이름
    collect: Callable[[], int]     # 각 수집기 파일의 collect() 함수
    max_age: timedelta | str       # 이 시간이 지나면 다시 수집. DAILY 면 "날짜가 바뀌면" 다시 수집


# 실행 순서대로 적습니다. (위에서 아래로 차례대로 실행)
#   max_age 는 각 수집기 파일 맨 위의 "수집 주기(예정)"에 맞췄습니다.
JOBS: list[Job] = [
    # 1) 지점 관련: 순서를 지켜야 함
    Job(cctv.API_NAME,             cctv.collect,             DAILY),
    Job(coast_point.API_NAME,      coast_point.collect,      DAILY),
    Job(tidebed.API_NAME,          tidebed.collect,          DAILY),
    Job(roms.API_NAME,             roms.collect,             DAILY),
    # 2) 자주 바뀌는 실시간 정보
    Job(tide_observation.API_NAME, tide_observation.collect, timedelta(hours=1)),
    Job(weather_warning.API_NAME,  weather_warning.collect,  timedelta(hours=1)),
    Job(typhoon.API_NAME,          typhoon.collect,          timedelta(hours=1)),
    Job(short_forecast.API_NAME,   short_forecast.collect,   timedelta(hours=3)),   # 3시간마다 발표
    Job(mid_sea_forecast.API_NAME, mid_sea_forecast.collect, timedelta(hours=12)),  # 06·18시 발표
    Job(mid_temperature.API_NAME,  mid_temperature.collect,  timedelta(hours=12)),
    # 3) 하루 1번이면 충분한 정보
    Job(tide_forecast.API_NAME,    tide_forecast.collect,    DAILY),
    Job(sun_moon.API_NAME,         sun_moon.collect,         DAILY),
    Job(lunar_calendar.API_NAME,   lunar_calendar.collect,   DAILY),
]

# 수집이 동시에 두 번 돌지 않게 하는 자물쇠.
#   예: 서버 시작 수집이 도는 중에 누군가 같은 함수를 또 부르면, 두 번째는 바로 돌아갑니다.
_lock = threading.Lock()


def is_fresh(last_success: datetime | None, now: datetime, max_age: timedelta | str) -> bool:
    """마지막 성공 시각이 아직 신선한지(다시 받을 필요가 없는지) 판단합니다.

    - last_success 가 None : 한 번도 성공한 적 없음 → 신선하지 않음 (수집해야 함)
    - DAILY      : 한국 날짜가 오늘과 같으면 신선함
                   astimezone(now.tzinfo) → DB 에서 받은 시각을 한국 시간으로 맞춘 뒤 날짜 비교
    - timedelta  : 지금 - 마지막 성공 < max_age 이면 신선함
    """
    if last_success is None:
        return False
    if max_age == DAILY:
        return last_success.astimezone(now.tzinfo).date() == now.date()
    return now - last_success < max_age


def load_last_success() -> dict[str, datetime | None]:
    """collect_log 에서 {api_name: 마지막 성공 시각} 사전을 만듭니다. (DB 읽기 1번)"""
    with SessionLocal() as s:
        rows = s.execute(select(CollectLog.api_name, CollectLog.last_success_at)).all()
    return {name: last for name, last in rows}


def plan(force: bool = False) -> list[tuple[Job, bool]]:
    """각 수집기를 이번에 돌릴지 정합니다. [(Job, 돌릴지 여부), ...] 를 돌려줍니다."""
    now = now_kst()
    last = load_last_success()
    # .get(이름) : 사전에 없으면 None → 한 번도 수집 안 한 API 는 "수집해야 함"
    return [(job, force or not is_fresh(last.get(job.api_name), now, job.max_age)) for job in JOBS]


def run_startup_collect(force: bool = False, dry_run: bool = False) -> None:
    """오래된 데이터만 순서대로 수집합니다. 서버 시작 때 백그라운드 스레드에서 호출됩니다.

    - 어떤 오류가 나도 서버가 죽지 않도록, 바깥에서 한 번 더 넓게 잡습니다.
      (각 수집기도 안에서 오류를 잡아 collect_log 에 기록하므로, 여기까지 오는 오류는 드뭅니다)
    """
    # acquire(blocking=False) : 자물쇠를 기다리지 않고 바로 시도. 이미 잠겨 있으면 False
    if not _lock.acquire(blocking=False):
        print("[startup] 이미 수집이 진행 중이라 건너뜁니다.")
        return
    try:
        jobs = plan(force)
        todo = [job for job, run in jobs if run]
        print(f"[startup] 수집 대상 {len(todo)}개 / 전체 {len(jobs)}개"
              + (" (dry-run: 실제 호출 안 함)" if dry_run else ""))
        for job, run in jobs:
            print(f"  {'수집' if run else '건너뜀(신선함)':<10} {job.api_name}")
        if dry_run:
            return

        started = now_kst()
        for job in todo:
            try:
                job.collect()
            except Exception as e:  # noqa: BLE001  ← 한 수집기의 예상 못 한 오류가 다음 수집기를 막지 않게
                print(f"[startup] {job.api_name} 예상 못 한 오류: {type(e).__name__} (다음 수집기로 넘어감)")
        # total_seconds() : timedelta 를 초 단위 숫자로
        print(f"[startup] 서버 시작 수집 끝 ({(now_kst() - started).total_seconds():.0f}초)")
    except Exception as e:  # noqa: BLE001  ← DB 접속 실패 등. 서버는 계속 켜져 있어야 함
        print(f"[startup] 수집을 시작하지 못했습니다: {type(e).__name__}: {e}")
    finally:
        _lock.release()  # 성공하든 실패하든 자물쇠는 꼭 풀어 줌


def start_in_background() -> threading.Thread:
    """run_startup_collect 를 별도 스레드에서 시작하고 바로 돌아옵니다.

    - 왜 스레드인가? ROMS·TideBED 는 수 분이 걸립니다. 서버 시작 단계에서 그대로 실행하면
      수집이 끝날 때까지 서버가 요청을 받지 못합니다. 스레드로 돌리면 서버는 바로 응답하고
      (화면은 DB 의 기존 데이터를 보여 줌), 수집이 끝나는 대로 새 데이터로 바뀝니다.
    - daemon=True : 서버(메인 프로그램)가 꺼지면 이 스레드도 함께 끝납니다.
      수집 도중에 꺼져도 저장은 한 트랜잭션이라 rollback 되어 기존 데이터가 남습니다.
    """
    thread = threading.Thread(target=run_startup_collect, name="startup-collect", daemon=True)
    thread.start()
    return thread


# 직접 실행할 때만 아래가 돕니다. (서버가 import 할 때는 안 돎)
if __name__ == "__main__":
    run_startup_collect(force="--force" in sys.argv, dry_run="--dry-run" in sys.argv)
