# =============================================================================
# schemas/status.py : 영수증 양식 - 현황판 API 3개의 응답 모양
# -----------------------------------------------------------------------------
# - 식당으로 치면 "영수증 양식"입니다. 주방장(services)이 차린 접시(dict)를 손님에게 내기 전에
#   이 양식과 맞는지 확인하고, 양식에 있는 칸만 적어서 내보냅니다.
# - 카운터(routers/status.py)에서 이렇게 붙입니다.
#       @router.get("/status", response_model=SpotStatus)
#   response_model 을 붙이면 FastAPI 가
#     1) 응답이 이 모양인지 검사합니다. (칸이 빠졌거나 자료형이 다르면 서버 오류 → 실수를 바로 알아챔)
#     2) 양식에 없는 칸은 빼고 보냅니다. (주방장이 실수로 내부 값을 넣어도 손님에게 안 나감)
#     3) /docs(Swagger) 화면에 응답 모양을 표로 보여 줍니다.
# - 응답 키 이름은 snake_case 그대로입니다. (12-16 결정: 파이썬 이름 = JSON 이름)
#   그래서 화면(frontend/js/app.js)이 받는 JSON 은 응답 모델을 붙이기 전과 똑같습니다.
#
# [외부 라이브러리] 설치: pip install fastapi (pydantic 은 fastapi 와 함께 설치됨)
#   - pydantic 2.14.4 : 클래스로 "데이터 모양"을 정의하고, 값이 그 모양인지 검사·변환해 줌
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime
from typing import Literal  # Literal["a", "b"] : 이 값들 중 하나만 올 수 있다는 자료형 표시

# --- 외부 라이브러리 ---
from pydantic import BaseModel, Field

# 등급 4가지. Literal 로 적어 두면 /docs 에 "고를 수 있는 값"으로 보이고, 오타가 나면 검사에서 걸립니다.
Level = Literal["금지", "위험", "현장확인필요", "좋음"]


# -----------------------------------------------------------------------------
# 작은 묶음 (다른 응답 안에 들어가는 칸)
# -----------------------------------------------------------------------------
class TideTime(BaseModel):
    """다음 만조 또는 간조 하나."""

    # Field(description=...) : /docs 화면에 이 칸의 설명으로 보임
    at: datetime = Field(description="만조·간조 시각 (한국 시간)")
    level: float | None = Field(description="그때의 예측 조위 (cm)")


class Freshness(BaseModel):
    """API 하나의 신선도 (입고 장부 collect_log 기준)."""

    last_success_at: datetime | None = Field(description="마지막으로 수집에 성공한 시각. 한 번도 성공 못 했으면 null")
    stale: bool = Field(description="true 면 '최신 아님' (API별 기준 시간보다 오래됨)")


class Typhoon(BaseModel):
    """최근 태풍정보 한 건."""

    name: str | None = Field(description="태풍 이름")
    seq: int | None = Field(description="태풍 번호")
    issued_at: datetime | None = Field(description="발표 시각")
    location: str | None = Field(description="위치 설명")


# -----------------------------------------------------------------------------
# GET /api/spots : 지점 24곳 목록의 한 줄
# -----------------------------------------------------------------------------
class SpotSummary(BaseModel):
    """지점 카드 하나에 필요한 값만. 자세한 값은 /api/status 에서."""

    spot: str = Field(description="지점 이름", examples=["애월"])
    point_id: str = Field(description="지점 ID", examples=["beach_애월"])
    city: str = Field(description="행정시 (제주시·서귀포시)")
    latitude: float
    longitude: float
    level: Level = Field(description="바다상태 등급 (코드 규칙으로 정함)")
    water_temp: float | None = Field(description="예측 수온 (℃, ROMS)")
    wave_height: float | None = Field(description="파고 (m, 단기예보)")
    wind_speed: float | None = Field(description="풍속 (m/s, 단기예보)")
    stale: bool = Field(description="재료 중 하나라도 오래됐으면 true")


# -----------------------------------------------------------------------------
# GET /api/status?spot=애월 : 지점 하나의 지금 상태
# -----------------------------------------------------------------------------
class SpotStatus(SpotSummary):
    """지점 하나의 지금 상태 전체. SpotSummary 의 칸을 모두 물려받고 더 붙입니다.

    - class SpotStatus(SpotSummary) : 상속. 부모 클래스의 칸(spot, level …)을 그대로 가짐
    """

    base_time: datetime = Field(description="이 상태를 만든 기준 시각")
    # 바다
    water_temp_type: Literal["예측"] = Field(description="수온은 관측이 아니라 ROMS 예측값")
    current_speed: float | None = Field(description="예측 유속 (m/s, ROMS)")
    # 날씨 (단기예보)
    wind_dir: float | None = Field(description="풍향 (도)")
    wind_dir_name: str | None = Field(description="풍향 8방위 이름", examples=["북서"])
    air_temp: float | None = Field(description="기온 (℃)")
    sky: str | None = Field(description="하늘 상태 (맑음·구름많음·흐림)")
    rain_type: str | None = Field(description="강수 형태 (없음·비·비/눈·눈·소나기)")
    rain_prob: float | None = Field(description="강수확률 (%)")
    forecast_at: datetime | None = Field(description="사용한 단기예보의 예보 시각")
    # 물때
    tide_level: float | None = Field(description="지점의 지금 예측 조위 (cm, TideBED)")
    tide_station: str | None = Field(description="만조·간조를 가져온 가장 가까운 조위관측소")
    next_high_tide: TideTime | None = Field(description="다음 만조")
    next_low_tide: TideTime | None = Field(description="다음 간조")
    # 특보·신선도
    warnings: list[str] = Field(description="지금 발효 중인 특보 이름", examples=[["풍랑주의보"]])
    # dict[str, Freshness] : 키는 API 이름(예: "short_forecast"), 값은 Freshness 모양
    freshness: dict[str, Freshness] = Field(description="API별 마지막 성공 시각과 최신 아님 여부")
    # 브리핑
    briefing: str = Field(description="지금 바다 안내 문장 (AI 또는 기본 문장)")
    briefing_source: Literal["AI", "기본 문장"] = Field(description="briefing 을 누가 만들었는지")


# -----------------------------------------------------------------------------
# GET /api/warnings : 특보 띠
# -----------------------------------------------------------------------------
class WarningStatus(BaseModel):
    """지금 살아 있는 특보와 최근 태풍정보."""

    base_time: datetime = Field(description="이 응답을 만든 기준 시각")
    active: list[str] = Field(description="지금 발효 중인 특보 이름 (발표 이력에서 계산)")
    latest_title: str | None = Field(description="가장 최근 특보 발표 원문")
    latest_issued_at: datetime | None = Field(description="가장 최근 특보 발표 시각")
    typhoons: list[Typhoon] = Field(description="최근 태풍정보")
    stale: bool = Field(description="특보 자료가 오래됐으면 true")
    last_success_at: datetime | None = Field(description="특보 수집에 마지막으로 성공한 시각")
