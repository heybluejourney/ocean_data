# =============================================================================
# tests/test_briefing.py : 지점 브리핑 문장 정하기 (services/briefing.py) - 가짜 Gemini 사용
# -----------------------------------------------------------------------------
# 확인하는 규칙
#   1) 재료(값)가 그대로면 저장한 AI 문장을 다시 씀 (AI 안 부름)
#   2) 재료가 바뀌면 AI 를 다시 부름
#   3) 지점 1곳은 하루 2번까지만 실제로 부름. 다 쓰면 기본 문장
#   4) 실패하면 기본 문장, 5분 동안은 다시 안 부름
#   5) 요청이 나가지 않은 실패(키 없음, 전체 한도 소진)는 지점 횟수에서 빼 줌
#   6) 어떤 경우에도 예외를 올리지 않음 (화면은 떠야 하니까)
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# --- 우리 프로젝트 모듈 ---
from app.core.config import settings
from app.services import briefing
from app.services.briefing import get_briefing, spot_calls_today

KST = ZoneInfo("Asia/Seoul")
NOW = datetime.now(KST).replace(hour=12, minute=0, second=0, microsecond=0)  # 오늘 12시 (날짜는 오늘)


def test_first_call_uses_ai(fake_gemini, make_status):
    text, source = get_briefing(make_status(), NOW)
    assert source == "AI"
    assert text == fake_gemini.default_text
    assert fake_gemini.count == 1
    assert briefing.last_call["ok"] is True


def test_same_ingredients_reuse_saved_text(fake_gemini, make_status):
    first = get_briefing(make_status(), NOW)
    again = get_briefing(make_status(), NOW + timedelta(hours=3))
    assert again == first
    assert fake_gemini.count == 1  # 두 번째는 AI 를 부르지 않음


def test_changed_ingredients_call_again(fake_gemini, make_status):
    fake_gemini.reply("애월은 좋음입니다. 첫 번째").reply("애월은 좋음입니다. 두 번째")
    assert get_briefing(make_status(wave_height=0.3), NOW)[0].endswith("첫 번째")
    assert get_briefing(make_status(wave_height=0.4), NOW)[0].endswith("두 번째")
    assert fake_gemini.count == 2


def test_request_time_is_not_an_ingredient(fake_gemini, make_status):
    """base_time 처럼 매번 바뀌는 값이 달라도 AI 를 다시 부르면 안 됩니다."""
    get_briefing(make_status(base_time=NOW), NOW)
    get_briefing(make_status(base_time=NOW + timedelta(minutes=1)), NOW)
    assert fake_gemini.count == 1


# -----------------------------------------------------------------------------
# 지점별 하루 한도
# -----------------------------------------------------------------------------
def test_spot_limit_two_per_day(fake_gemini, make_status):
    results = [get_briefing(make_status(wave_height=h), NOW) for h in (0.1, 0.2, 0.3)]
    assert [source for _, source in results] == ["AI", "AI", "기본 문장"]
    assert results[2][0] == "애월 기본 문장"
    assert fake_gemini.count == 2
    assert spot_calls_today() == {"beach_애월": 2}


def test_after_limit_saved_ai_text_still_used(fake_gemini, make_status):
    """한도를 다 쓴 뒤라도 재료가 마지막 AI 문장 때와 같으면 그 문장을 씁니다."""
    get_briefing(make_status(wave_height=0.1), NOW)
    second = get_briefing(make_status(wave_height=0.2), NOW)
    get_briefing(make_status(wave_height=0.3), NOW)   # 한도 소진 → 기본 문장
    assert get_briefing(make_status(wave_height=0.2), NOW) == second
    assert fake_gemini.count == 2


def test_spot_limit_is_per_spot(fake_gemini, make_status):
    for h in (0.1, 0.2, 0.3):
        get_briefing(make_status(wave_height=h), NOW)
    other = make_status(spot="협재", point_id="beach_협재")
    assert get_briefing(other, NOW)[1] == "AI"   # 애월이 다 써도 협재는 따로
    assert spot_calls_today() == {"beach_애월": 2, "beach_협재": 1}


def test_spot_limit_resets_next_day(fake_gemini, make_status):
    for h in (0.1, 0.2, 0.3):
        get_briefing(make_status(wave_height=h), NOW)
    assert get_briefing(make_status(wave_height=0.4), NOW + timedelta(days=1))[1] == "AI"
    assert fake_gemini.count == 3


def test_spot_limit_setting(fake_gemini, make_status, monkeypatch):
    monkeypatch.setattr(settings, "ai_daily_calls_per_spot", 1)
    assert get_briefing(make_status(wave_height=0.1), NOW)[1] == "AI"
    assert get_briefing(make_status(wave_height=0.2), NOW)[1] == "기본 문장"

    monkeypatch.setattr(settings, "ai_daily_calls_per_spot", 0)  # 0 = 제한 없음
    assert get_briefing(make_status(wave_height=0.3), NOW)[1] == "AI"


# -----------------------------------------------------------------------------
# 실패 → 기본 문장
# -----------------------------------------------------------------------------
def test_failure_falls_back_and_counts(fake_gemini, make_status):
    fake_gemini.fail_http(503)
    assert get_briefing(make_status(), NOW) == ("애월 기본 문장", "기본 문장")
    assert spot_calls_today() == {"beach_애월": 1}   # 요청이 나갔으므로 1번
    assert briefing.last_call["ok"] is False
    assert "503" in briefing.last_call["error"]


def test_failure_waits_before_retry(fake_gemini, make_status):
    fake_gemini.fail_http(429)
    get_briefing(make_status(), NOW)
    get_briefing(make_status(), NOW + timedelta(minutes=4))   # 5분 안 → 안 부름
    assert fake_gemini.count == 1
    text, source = get_briefing(make_status(), NOW + timedelta(minutes=6))  # 5분 지남 → 다시 부름
    assert source == "AI"
    assert fake_gemini.count == 2


def test_rule_violation_falls_back(fake_gemini, make_status):
    """AI 답에 등급 글자가 없으면(규칙 위반) 그 답은 버리고 기본 문장."""
    fake_gemini.reply("애월 바다가 정말 멋져요!")
    assert get_briefing(make_status(level="위험"), NOW)[1] == "기본 문장"
    assert "규칙 위반" in briefing.last_call["error"]
    assert spot_calls_today() == {"beach_애월": 1}


def test_not_sent_is_refunded(fake_gemini, make_status, monkeypatch):
    """키가 없어서 보내지 않았으면 지점 횟수를 쓰지 않은 것으로 되돌립니다."""
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert get_briefing(make_status(), NOW)[1] == "기본 문장"
    assert spot_calls_today() == {}
    assert fake_gemini.count == 0

    # 키를 다시 넣으면 그 지점은 2번을 온전히 쓸 수 있어야 함 (5분 쉬기가 끝난 뒤)
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    later = NOW + timedelta(minutes=6)
    assert get_briefing(make_status(), later)[1] == "AI"
    assert get_briefing(make_status(wave_height=0.2), later)[1] == "AI"


def test_global_limit_does_not_use_spot_count(fake_gemini, make_status, monkeypatch):
    """서버 전체 하루 한도에 막힌 호출도 지점 횟수에서 빠져야 합니다."""
    monkeypatch.setattr(settings, "ai_daily_call_limit", 1)
    get_briefing(make_status(spot="협재", point_id="beach_협재"), NOW)  # 전체 1번 사용
    assert get_briefing(make_status(), NOW)[1] == "기본 문장"           # 애월: 전체 한도에 막힘
    assert spot_calls_today() == {"beach_협재": 1}
    assert fake_gemini.count == 1


def test_prompt_error_never_raises(fake_gemini, make_status):
    """대본을 만들다 오류가 나도 예외 대신 기본 문장. 지점 횟수도 쓰지 않음."""
    broken = make_status(next_high_tide={"at": "시각이 아닌 글자"})  # :%H:%M 서식에서 오류
    assert get_briefing(broken, NOW) == ("애월 기본 문장", "기본 문장")
    assert spot_calls_today() == {}
    assert fake_gemini.count == 0


def test_internet_blocked_never_raises(make_status):
    """fake_gemini 없이(인터넷 막힘) 불러도 예외 없이 기본 문장이 나와야 합니다."""
    assert get_briefing(make_status(), NOW)[1] == "기본 문장"
