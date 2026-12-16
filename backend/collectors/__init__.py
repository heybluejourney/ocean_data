# =============================================================================
# collectors/ : 입고 담당 (공공 API → 손질 → DB 저장)
# -----------------------------------------------------------------------------
# - common.py      : 모든 수집기가 함께 쓰는 도구 (API 호출, 429 재시도, 교체 저장, 수집 기록,
#                    기상청 발표 시각 고르기)
# - jeju_points.py : 제주 수집 범위 (관측소 코드, 해수욕장 좌표, 격자, 지역 코드)
#
# 수집기 13개 (파일 이름 → 저장하는 테이블)
#   제주시      cctv.py             → jeju_cctv           월파 감시 CCTV
#   (지점 목록) coast_point.py      → coast_point         CCTV 19곳 + 해수욕장 좌표 (API 호출 없이 만듦,
#                                                          새 지점만 TideBED 바다 쪽 좌표 찾기)
#   해양조사원  tide_observation.py → tide_observation    조위관측소 관측값
#               tide_forecast.py    → tide_forecast       조석예보 만조·간조
#               tidebed.py          → tidebed_prediction  TideBED 예측 조위 (coast_point 지점)
#               roms.py             → roms_forecast       ROMS 예측 수온·해류 (coast_point 지점)
#   기상청      short_forecast.py   → short_forecast      단기예보
#               mid_sea_forecast.py → mid_sea_forecast    중기해상예보
#               mid_temperature.py  → mid_temperature     중기기온예보
#               weather_warning.py  → weather_warning     기상특보 목록
#               typhoon.py          → typhoon_info        태풍정보
#   천문연구원  sun_moon.py         → sun_moon            해·달 출몰
#               lunar_calendar.py   → lunar_calendar      음양력
#
# - 실행 순서: cctv → coast_point → tidebed·roms (coast_point 가 jeju_cctv 를 읽고, 두 수집기가 coast_point 를 읽음)
# - 실행은 backend 폴더에서 모듈 이름으로 합니다.
#       python -m collectors.cctv
# - startup.py : 서버가 켜질 때 위 13개를 순서대로 실행합니다. (app/main.py 의 lifespan 에서 호출)
#                collect_log 를 보고 아직 신선한 데이터는 건너뛰어 호출 한도를 아낍니다.
#       python -m collectors.startup --dry-run   → 무엇을 수집할지 목록만 확인 (API 호출 없음)
# =============================================================================
