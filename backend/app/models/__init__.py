# =============================================================================
# models/__init__.py : 모델(테이블 클래스) 모아 두기
# -----------------------------------------------------------------------------
# - 이 폴더의 모델을 여기서 한 번씩 import 해 둡니다.
#   그러면 "from app import models" 한 줄만으로 모든 모델이 Base.metadata(테이블 목록표)에 등록됩니다.
#   → 테이블을 만들 때(core/init_db.py) 빠뜨리는 테이블이 없어집니다.
# - 새 모델 파일을 만들면 아래에 import 한 줄과 __all__ 에 이름을 추가합니다.
# =============================================================================

# --- 우리 프로젝트 모듈 ---
from app.models.cctv import JejuCctv  # 제주시 월파 감시 CCTV (jeju_cctv)
from app.models.coast_point import CoastPoint  # TideBED·ROMS를 받을 해안 지점 목록 (coast_point)
from app.models.collect_log import CollectLog  # API별 수집 기록 (collect_log)
from app.models.roms import RomsForecast  # 해양조사원 ROMS 예측 수온·해류 (roms_forecast)
from app.models.tide_forecast import TideForecast  # 해양조사원 조석예보 만조·간조 (tide_forecast)
from app.models.tide_observation import TideObservation  # 해양조사원 조위관측소 관측값 (tide_observation)
from app.models.tidebed import TidebedPrediction  # 해양조사원 TideBED 예측 조위 (tidebed_prediction)
from app.models.short_forecast import ShortForecast  # 기상청 단기예보 (short_forecast)
from app.models.mid_sea_forecast import MidSeaForecast  # 기상청 중기해상예보 (mid_sea_forecast)
from app.models.mid_temperature import MidTemperature  # 기상청 중기기온예보 (mid_temperature)
from app.models.weather_warning import WeatherWarning  # 기상청 기상특보 목록 (weather_warning)
from app.models.typhoon import TyphoonInfo  # 기상청 태풍정보 (typhoon_info)
from app.models.sun_moon import SunMoon  # 천문연구원 해·달 출몰 (sun_moon)
from app.models.lunar_calendar import LunarCalendar  # 천문연구원 음양력 (lunar_calendar)

# __all__ : "from app.models import *" 했을 때 가져갈 이름 목록 (이 패키지가 공개하는 이름)
__all__ = [
    "JejuCctv",
    "CoastPoint",
    "CollectLog",
    "TideObservation",
    "TideForecast",
    "TidebedPrediction",
    "RomsForecast",
    "ShortForecast",
    "MidSeaForecast",
    "MidTemperature",
    "WeatherWarning",
    "TyphoonInfo",
    "SunMoon",
    "LunarCalendar",
]
