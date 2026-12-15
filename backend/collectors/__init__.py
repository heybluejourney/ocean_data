# =============================================================================
# collectors/ : 입고 담당 (공공 API → 손질 → DB 저장)
# -----------------------------------------------------------------------------
# - common.py      : 모든 수집기가 함께 쓰는 도구 (API 호출, 429 재시도, 교체 저장, 수집 기록,
#                    기상청 발표 시각 고르기)
# - jeju_points.py : 제주 수집 범위 (관측소 코드, 좌표, 격자, 지역 코드)
#
# 수집기 12개 (파일 이름 → 저장하는 테이블)
#   제주시      cctv.py             → jeju_cctv           월파 감시 CCTV
#   해양조사원  tide_observation.py → tide_observation    조위관측소 관측값
#               tide_forecast.py    → tide_forecast       조석예보 만조·간조
#               tidebed.py          → tidebed_prediction  TideBED 예측 조위
#               roms.py             → roms_forecast       ROMS 예측 수온·해류
#   기상청      short_forecast.py   → short_forecast      단기예보
#               mid_sea_forecast.py → mid_sea_forecast    중기해상예보
#               mid_temperature.py  → mid_temperature     중기기온예보
#               weather_warning.py  → weather_warning     기상특보 목록
#               typhoon.py          → typhoon_info        태풍정보
#   천문연구원  sun_moon.py         → sun_moon            해·달 출몰
#               lunar_calendar.py   → lunar_calendar      음양력
#
# - 실행은 backend 폴더에서 모듈 이름으로 합니다.
#       python -m collectors.cctv
# =============================================================================
