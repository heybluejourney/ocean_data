# =============================================================================
# services/briefing.py : 주방장(service) - 지점 브리핑 문장 정하기 (AI 문장 또는 기본 문장)
# -----------------------------------------------------------------------------
# - 순서
#     1) 저장해 둔 문장이 있고 재료(값)가 그대로면 → 저장한 문장을 그대로 (AI 안 부름)
#     2) 아니면 AI 에게 부탁 (prompt.py 대본 → ai_client.py 전화)
#     3) AI 가 실패하거나 규칙을 어기면 → 기본 문장 (services/status.py 의 default_briefing)
# - 왜 저장해 두나? (note/3.service.md 4번)
#   손님이 새로고침할 때마다 AI 를 부르면 느리고, 무료 등급 호출 한도(분당·하루)도 금방 찹니다.
#   등급·파고·풍속 같은 재료가 바뀌었을 때만 새 문장을 만듭니다.
#   (단기예보가 1시간 간격이라, 같은 지점은 보통 1시간에 한 번 정도만 AI 를 부름)
# - 저장 장소는 파이썬 딕셔너리(메모리)입니다. 서버를 다시 켜면 비워지고, 처음 볼 때 다시 만듭니다.
#
# [외부 라이브러리] 없음
# =============================================================================

# --- 기본 내장 모듈 ---
import threading  # threading.Lock : 여러 요청이 동시에 저장소를 고칠 때 엉키지 않게 막는 자물쇠
from datetime import datetime, timedelta

# --- 우리 프로젝트 모듈 ---
from app.common import ai_client
from app.common.prompt import build_briefing_prompt, clean_briefing

# AI 가 실패한 뒤 이 시간 동안은 다시 부르지 않고 기본 문장을 씁니다.
#   한도 초과(429)·서버 혼잡(503) 때 매 요청마다 다시 걸면 상황만 나빠지므로 잠깐 쉬어 줌
RETRY_AFTER = timedelta(minutes=5)

# 저장소: {point_id: {"key": 재료 묶음, "text": 문장, "source": "AI"/"기본 문장", "at": 만든 시각}}
_cache: dict[str, dict] = {}
_lock = threading.Lock()

# 마지막으로 AI 를 실제로 부른 결과 (/api/health 에서 보여 줌)
#   health 를 부를 때마다 AI 를 새로 호출하면 무료 한도를 쓰게 되므로, 브리핑 때의 결과를 기억해 둡니다.
last_call: dict = {"at": None, "ok": None, "error": None}


def _ingredients(status: dict) -> tuple:
    """문장에 들어가는 재료만 모은 묶음(튜플). 이 묶음이 같으면 문장도 같아도 됩니다.

    - 튜플은 == 로 통째 비교할 수 있어서 "재료가 바뀌었나?"를 한 번에 확인합니다.
    - base_time(요청 시각)처럼 매번 바뀌는 값은 넣지 않습니다. (넣으면 매번 AI 를 부르게 됨)
    """
    high, low = status["next_high_tide"], status["next_low_tide"]
    return (
        status["level"], status["wave_height"], status["wind_speed"], status["wind_dir_name"],
        status["water_temp"] and round(status["water_temp"], 1), status["air_temp"],
        status["sky"], status["rain_type"], status["rain_prob"],
        high and high["at"], low and low["at"], tuple(status["warnings"]),
    )


def get_briefing(status: dict, now: datetime) -> tuple[str, str]:
    """지점 상태에 맞는 (브리핑 문장, 출처)를 돌려줍니다. 출처는 "AI" 또는 "기본 문장".

    - status["briefing"] 에는 build_status 가 넣어 둔 기본 문장이 이미 들어 있습니다.
    - 이 함수는 절대 예외를 올리지 않습니다. AI 가 어떻게 실패해도 화면은 떠야 하니까요.
    """
    point_id = status["point_id"]
    key = _ingredients(status)
    fallback = status["briefing"]  # 기본 문장

    # with _lock: 자물쇠를 잠그고 블록이 끝나면 자동으로 풂 (저장소 읽기는 짧게)
    with _lock:
        saved = _cache.get(point_id)
    if saved and saved["key"] == key:
        if saved["source"] == "AI":
            return saved["text"], "AI"                 # 1) 재료 그대로 → 저장한 AI 문장
        if now - saved["at"] < RETRY_AFTER:
            return fallback, "기본 문장"                # 최근에 실패함 → 잠깐 쉬는 중

    # 2) AI 에게 부탁
    try:
        answer = ai_client.generate(build_briefing_prompt(status))
        text = clean_briefing(answer, status["level"])
        if text is None:
            raise ai_client.AIError("답에 등급이 없음 (규칙 위반)")
        result = {"key": key, "text": text, "source": "AI", "at": now}
        last_call.update(at=now, ok=True, error=None)  # dict.update(키=값, ...) : 여러 값을 한 번에 바꿈
    except Exception as e:  # noqa: BLE001  ← AIError 뿐 아니라 대본 만들기 오류까지 모두 기본 문장으로
        # 3) 실패 → 기본 문장. 원인은 서버 터미널에만 출력 (손님 화면에는 안 보임)
        print(f"[briefing] {status['spot']} AI 실패 → 기본 문장: {e}")
        result = {"key": key, "text": fallback, "source": "기본 문장", "at": now}
        last_call.update(at=now, ok=False, error=str(e))  # 오류 문장에는 키 값이 들어가지 않음

    with _lock:
        _cache[point_id] = result
    return result["text"], result["source"]
