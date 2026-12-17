# =============================================================================
# tests/test_prompt.py : AI 대본 만들기와 답 검사 (common/prompt.py) - DB·인터넷 필요 없음
# -----------------------------------------------------------------------------
# - build_briefing_prompt : 지금 값만 넣고, 값이 없는 줄은 빼야 합니다. (AI 가 지어낼 거리를 줄임)
# - clean_briefing        : 마크다운 정리 + "등급 글자가 그대로 있는지" 검사 (판단은 코드 원칙)
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 우리 프로젝트 모듈 ---
from app.common.prompt import MAX_LENGTH, build_briefing_prompt, clean_briefing


def test_prompt_contains_level_and_values(make_status):
    prompt = build_briefing_prompt(make_status(level="위험", wave_height=1.8, wind_speed=11.0))
    assert "첫 문장에 등급 '위험'을 그대로 써" in prompt
    assert "- 지점: 애월" in prompt
    assert "- 파고: 1.8m" in prompt
    assert "- 풍속: 11.0m/s" in prompt
    assert "- 풍향: 북서풍" in prompt
    assert "- 수온(예측값): 16.2℃" in prompt   # 소수 첫째 자리로 반올림
    assert "- 다음 만조: 15:30" in prompt
    assert "- 발효 중 특보: 없음" in prompt


def test_prompt_skips_missing_values(make_status):
    """값이 None 인 항목은 줄째로 빠져야 합니다. ("파고: None" 이 들어가면 AI 가 헷갈림)"""
    prompt = build_briefing_prompt(make_status(
        wave_height=None, wind_dir_name=None, water_temp=None, next_high_tide=None,
    ))
    assert "None" not in prompt
    assert "- 파고:" not in prompt
    assert "- 풍향:" not in prompt
    assert "- 수온" not in prompt
    assert "- 다음 만조:" not in prompt
    assert "- 다음 간조: 21:40" in prompt  # 있는 값은 그대로


def test_prompt_lists_warnings(make_status):
    prompt = build_briefing_prompt(make_status(level="금지", warnings=["풍랑주의보", "강풍주의보"]))
    assert "- 발효 중 특보: 풍랑주의보, 강풍주의보" in prompt


def test_clean_removes_markdown():
    answer = "**애월**은 지금 좋음입니다.\n- 파고가 낮습니다.\n# 즐거운 시간 되세요"
    assert clean_briefing(answer, "좋음") == "애월은 지금 좋음입니다. 파고가 낮습니다. 즐거운 시간 되세요"


def test_clean_rejects_answer_without_level():
    """AI 가 등급을 바꾸거나 빠뜨리면 None → 기본 문장으로 대신."""
    assert clean_briefing("애월 바다는 지금 아주 좋아요.", "현장확인필요") is None
    assert clean_briefing("애월 바다는 지금 좋음입니다.", "위험") is None


def test_clean_cuts_long_answer():
    answer = "좋음 " + "가" * 500
    text = clean_briefing(answer, "좋음")
    assert len(text) == MAX_LENGTH + 1   # 잘라 낸 뒤 "…" 한 글자
    assert text.endswith("…")
