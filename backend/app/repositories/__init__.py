# =============================================================================
# repositories/ : 창고 직원 - DB에서 데이터를 "꺼내기(조회)"만 전담하는 곳
# -----------------------------------------------------------------------------
# - 주방장(services)은 "애월의 지금 수온 줘"라고만 부탁하고,
#   어느 테이블에서 어떤 조건으로 꺼내는지는 이 폴더의 함수만 압니다. (note/5.repository.md)
# - 넣기·지우기는 입고 담당(collectors)이 하고, 창고 직원은 읽기만 합니다.
# - 모든 함수의 첫 번째 인자는 db(세션 = 창고 출입증)입니다.
#   출입증은 부르는 쪽(라우터의 Depends(get_db), 또는 with SessionLocal() as db)이 발급해서 건네줍니다.
#   창고 직원이 직접 출입증을 만들지 않아야, 한 요청 안의 여러 꺼내기가 같은 출입증을 함께 씁니다.
# - "지금"이 필요한 함수는 now 를 인자로 받습니다. (시간대가 붙은 datetime)
#   함수 안에서 datetime.now()를 부르지 않는 이유: 테스트할 때 "12-16 14시라고 치고" 꺼내 볼 수 있게.
#
# 파일 목록 (import 해서 쓰는 법: from app.repositories import roms_repo)
#   point_repo       : 해안 지점 목록, 이름으로 지점 찾기           (coast_point)
#   observation_repo : 조위관측소의 가장 최근 관측 1줄               (tide_observation)
#   roms_repo        : 지점 앞 격자의 지금 예측 수온·유속 1줄         (roms_forecast)
#   forecast_repo    : 지금과 가장 가까운 단기예보 (파고 WAV, 풍속 WSD 등) (short_forecast)
#   tide_repo        : 다음 만조·간조, 가장 가까운 관측소, 지점의 지금 예측 조위 (tide_forecast, tidebed_prediction)
#   warning_repo     : 최근 기상특보 발표 목록, 최근 태풍정보          (weather_warning, typhoon_info)
#   log_repo         : API별 마지막 수집 기록 ("최신 아님" 판단용)    (collect_log)
#
# 직접 실행해서 꺼내 보기: (backend 폴더에서) python -m app.repositories
# =============================================================================
