# =============================================================================
# repositories/__main__.py : 창고 직원들에게 실제로 꺼내 보게 하는 확인용 실행 파일
# -----------------------------------------------------------------------------
# - 실행: (backend 폴더에서) python -m app.repositories [지점이름]
#     예) python -m app.repositories          → 애월
#         python -m app.repositories 중문
#   · 패키지 폴더 안에 __main__.py 가 있으면 "python -m 패키지이름" 으로 이 파일이 실행됩니다.
# - 서버(uvicorn)를 켜지 않고도, 창고 직원 함수가 진짜 DB에서 무엇을 꺼내는지 눈으로 확인합니다.
# - 이 파일은 읽기만 합니다. DB 내용은 바뀌지 않습니다.
#
# [외부 라이브러리] 없음 (우리 프로젝트 모듈만 사용, 그 안에서 SQLAlchemy 사용)
# =============================================================================

# --- 기본 내장 모듈 ---
import sys  # sys.argv : 명령줄에서 받은 값 목록. sys.argv[1] = 첫 번째 값(지점 이름)
from datetime import datetime
from zoneinfo import ZoneInfo  # 시간대. "Asia/Seoul" = 한국 시간(+09:00)

# --- 우리 프로젝트 모듈 ---
from app.core.database import SessionLocal
from app.repositories import (
    forecast_repo,
    log_repo,
    observation_repo,
    point_repo,
    roms_repo,
    tide_repo,
    warning_repo,
)

KST = ZoneInfo("Asia/Seoul")


def show(spot_name: str) -> None:
    """지점 하나에 대해 창고 직원 7명을 차례로 불러 결과를 출력합니다."""
    now = datetime.now(KST)  # 지금 시각 (시간대 포함). DB 시각 열이 시간대를 가지므로 맞춰 줌
    print(f"기준 시각: {now:%Y-%m-%d %H:%M} / 지점: {spot_name}\n")

    # with SessionLocal() as db : 출입증(세션)을 발급받고, 블록이 끝나면 자동으로 반납(close)
    with SessionLocal() as db:
        # 1) 지점 찾기 → 좌표·행정시·ID 를 얻음
        point = point_repo.find_by_name(db, spot_name)
        if point is None:
            names = ", ".join(p.name for p in point_repo.find_all(db))
            print(f"없는 지점입니다. 있는 지점: {names}")
            return
        print(f"[point_repo]       {point.point_id} / {point.city} / ({point.latitude}, {point.longitude})")

        # 2) 지점 앞 바다의 예측 수온 (ROMS)
        roms = roms_repo.find_now(db, point.latitude, point.longitude, now)
        if roms:
            print(f"[roms_repo]        {roms.predicted_at:%m-%d %H:%M} 격자({roms.latitude}, {roms.longitude}) 수온 {roms.water_temp}℃")

        # 3) 행정시 격자의 단기예보 (파고·풍속 등)
        fcst = forecast_repo.find_now_many(db, point.city, now)
        values = ", ".join(f"{code}={row.fcst_value}" for code, row in fcst.items())
        print(f"[forecast_repo]    {point.city}: {values}")

        # 4) 지점의 지금 예측 조위 (TideBED)
        tide_now = tide_repo.find_point_now(db, point.point_id, now)
        if tide_now:
            print(f"[tide_repo]        {tide_now.predicted_at:%m-%d %H:%M} 예측 조위 {tide_now.tide_level}cm")

        # 5) 제주 관측소(DT_0004)의 최근 관측값과 다음 만조
        obs = observation_repo.find_latest(db, "DT_0004")
        if obs:
            print(f"[observation_repo] 제주 관측소 {obs.observed_at:%m-%d %H:%M} 수온 {obs.water_temp}℃")
        high = tide_repo.find_next(db, "DT_0004", now, is_high_tide=True)
        print(f"[tide_repo]        제주 다음 만조: {high.predicted_at:%m-%d %H:%M}" if high else
              "[tide_repo]        제주 다음 만조: 없음 (조석예보 입고가 오래됨)")

        # 6) 최근 특보 (72시간)
        warnings = warning_repo.find_recent(db, now)
        print(f"[warning_repo]     최근 72시간 특보 {len(warnings)}건" +
              (f", 가장 최근: {warnings[0].title}" if warnings else ""))
        print(f"[warning_repo]     최근 태풍정보 {len(warning_repo.find_recent_typhoons(db, now))}건")

        # 7) 입고 장부
        print("[log_repo]         API별 마지막 성공 시각")
        for log in log_repo.find_all(db):
            when = f"{log.last_success_at:%m-%d %H:%M}" if log.last_success_at else "없음"
            print(f"    {log.api_name:<20} {log.last_status:<8} {when}")


# 직접 실행할 때만 아래가 돕니다. (다른 파일이 import 할 때는 안 돎)
if __name__ == "__main__":
    # 명령줄에 지점 이름을 주면 그 지점, 안 주면 애월
    show(sys.argv[1] if len(sys.argv) > 1 else "애월")
