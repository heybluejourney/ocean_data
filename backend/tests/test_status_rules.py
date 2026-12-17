# =============================================================================
# tests/test_status_rules.py : 등급 규칙과 기본 문장 (services/status.py) - DB 필요 없음
# -----------------------------------------------------------------------------
# - "판단은 코드" 원칙: 같은 숫자를 넣으면 언제나 같은 등급이 나와야 합니다.
#   그래서 기준값의 경계(1.5m, 10m/s, 0.5m, 5m/s)를 하나씩 넣어 봅니다.
# - @pytest.mark.parametrize("이름들", [값 묶음, ...]) : 같은 테스트를 값만 바꿔 여러 번 실행
#   한 줄 한 줄이 따로 성공·실패로 표시되어 어느 경우가 틀렸는지 바로 보입니다.
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime, timedelta

# --- 외부 라이브러리 ---
import pytest

# --- 우리 프로젝트 모듈 ---
from app.services.status import (
    KST, SOURCE_LABELS, STALE_HOURS, calc_level, default_briefing, is_stale, wind_dir_name,
)
from collectors.startup import JOBS


# -----------------------------------------------------------------------------
# calc_level : 등급 정하기
# -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "wave, wind, warnings, expected",
    [
        # 금지: 풍랑·태풍 특보가 있으면 숫자와 상관없이 금지
        (0.1, 1.0, ["풍랑주의보"], "금지"),
        (0.1, 1.0, ["태풍경보"], "금지"),
        (None, None, ["강풍주의보", "풍랑경보"], "금지"),
        # 풍랑·태풍이 아닌 특보는 금지가 아님 → 숫자로 판단
        (0.3, 2.0, ["강풍주의보"], "좋음"),
        (0.3, 2.0, ["호우주의보"], "좋음"),
        # 위험: 파고 1.5 "이상" 또는 풍속 10 "이상" (경계값 포함)
        (1.5, 1.0, [], "위험"),
        (1.49, 1.0, [], "현장확인필요"),
        (0.1, 10.0, [], "위험"),
        (0.1, 9.9, [], "현장확인필요"),
        (2.0, None, [], "위험"),        # 풍속이 없어도 파고만으로 위험
        (None, 12.0, [], "위험"),
        # 좋음: 파고 0.5 "이하" 그리고 풍속 5 "이하" (둘 다)
        (0.5, 5.0, [], "좋음"),
        (0.51, 5.0, [], "현장확인필요"),
        (0.5, 5.1, [], "현장확인필요"),
        # 값이 비어 있으면 좋다고 단정할 수 없음
        (None, 3.0, [], "현장확인필요"),
        (0.3, None, [], "현장확인필요"),
        (None, None, [], "현장확인필요"),
    ],
)
def test_calc_level(wave, wind, warnings, expected):
    assert calc_level(wave, wind, warnings) == expected
    # assert 조건 : 조건이 False 이면 테스트 실패. pytest 가 양쪽 값을 자세히 보여 줌


# -----------------------------------------------------------------------------
# wind_dir_name : 풍향 각도 → 8방위
# -----------------------------------------------------------------------------
@pytest.mark.parametrize(
    "degree, expected",
    [(0, "북"), (22.4, "북"), (22.5, "북동"), (90, "동"), (180, "남"), (270, "서"),
     (315, "북서"), (337.4, "북서"), (337.5, "북"), (359.9, "북"), (360, "북"), (None, None)],
)
def test_wind_dir_name(degree, expected):
    assert wind_dir_name(degree) == expected


# -----------------------------------------------------------------------------
# is_stale : 신선도
# -----------------------------------------------------------------------------
def test_is_stale():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=KST)
    assert is_stale(None, now, 6) is True                          # 한 번도 성공 못 함
    assert is_stale(now - timedelta(hours=5), now, 6) is False
    assert is_stale(now - timedelta(hours=6), now, 6) is False      # 딱 6시간은 아직 신선 (> 비교)
    assert is_stale(now - timedelta(hours=6, minutes=1), now, 6) is True


def test_stale_names_match_collectors():
    """신선도 표(STALE_HOURS)의 이름이 실제 수집기 이름(collect_log 의 api_name)과 같아야 합니다.

    이름에 오타가 있으면 장부에서 못 찾아 "한 번도 수집 안 함 → 항상 최신 아님"으로 잘못 표시됩니다.
    """
    job_names = {job.api_name for job in JOBS}
    assert set(STALE_HOURS) <= job_names  # <= : 왼쪽 집합이 오른쪽 집합에 모두 들어 있는가 (부분집합)
    assert set(SOURCE_LABELS) == set(STALE_HOURS)  # 화면 이름표도 빠짐없이


# -----------------------------------------------------------------------------
# default_briefing : AI 없이 만드는 기본 문장
# -----------------------------------------------------------------------------
def test_default_briefing_full(make_status):
    text = default_briefing(make_status(wave_height=0.5, wind_speed=3.0, water_temp=16.24))
    assert text.startswith("애월 바다는 지금 '좋음'이에요.")
    assert "파고 0.5m" in text
    assert "풍속 3m/s(북서풍)" in text   # :g 서식 → 3.0 이 아니라 3
    assert "수온 16.2℃(예측)" in text    # 소수 첫째 자리까지


def test_default_briefing_skips_missing_values(make_status):
    """값이 없는 항목은 문장에서 빠지고, 'None' 같은 글자가 나오면 안 됩니다."""
    text = default_briefing(make_status(
        level="현장확인필요", wave_height=None, wind_speed=None, water_temp=None, wind_dir_name=None,
    ))
    assert text == "애월 바다는 지금 '현장확인필요'이에요."
    assert "None" not in text


def test_default_briefing_warning_and_stale(make_status):
    status = make_status(
        level="금지",
        warnings=["풍랑주의보"],
        freshness={
            "short_forecast": {"last_success_at": None, "stale": True},
            "weather_warning": {"last_success_at": None, "stale": False},
        },
    )
    text = default_briefing(status)
    assert "발효 중 특보: 풍랑주의보." in text
    assert "(단기예보 자료가 최신이 아니에요.)" in text
    assert "기상특보 자료" not in text  # 신선한 자료는 안내하지 않음
