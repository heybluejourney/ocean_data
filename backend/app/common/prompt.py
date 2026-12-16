# =============================================================================
# common/prompt.py : 전화 대본 - AI 에게 무엇을, 어떤 규칙으로 쓰라고 할지
# -----------------------------------------------------------------------------
# - 원칙: "판단은 코드, 문장은 AI" (note/3.service.md 4번)
#     · 등급은 주방장(calc_level)이 이미 정했습니다. AI 는 등급을 바꾸지 않고 문장으로만 옮깁니다.
#     · 날재료(ROMS 수천 행)를 주지 않고, 지점의 "지금 값" 몇 개만 줍니다. → 빠르고, 지어낼 거리가 적음
# - build_briefing_prompt() : 지금 상태(dict) → 대본 문자열
# - clean_briefing()        : AI 답을 화면에 붙이기 좋게 다듬기 + 규칙을 지켰는지 검사
#
# [외부 라이브러리] 없음
# =============================================================================

# --- 기본 내장 모듈 ---
import re  # 정규식: 공백 정리, 마크다운 기호 지우기

# 등급마다 AI 에게 알려 줄 뜻 (AI 가 "현장확인필요"를 "좋음"처럼 쓰지 않게)
LEVEL_MEANINGS = {
    "금지": "풍랑·태풍 특보 중이라 바다 활동을 하면 안 됨",
    "위험": "파도나 바람이 강해서 바다 활동이 위험함",
    "현장확인필요": "좋다고 단정할 수 없으니 현장에서 상태를 직접 확인해야 함",
    "좋음": "파도와 바람이 약한 편임",
}

MAX_LENGTH = 300  # 화면 카드에 넣을 최대 글자 수. 넘으면 자름


def _line(label: str, value, unit: str = "") -> str | None:
    """값이 있을 때만 "- 파고: 0.5m" 같은 한 줄을 만듭니다. 값이 None 이면 None (대본에서 뺌)."""
    if value is None or value == []:
        return None
    return f"- {label}: {value}{unit}"


def build_briefing_prompt(status: dict) -> str:
    """지점의 지금 상태(services/status.py 의 build_status 결과)로 브리핑 대본을 만듭니다."""
    high, low = status["next_high_tide"], status["next_low_tide"]
    # 시각은 "17:30"처럼 짧게. :%H:%M → 시:분 형식 (datetime 의 서식 지정)
    lines = [
        _line("지점", status["spot"]),
        _line("등급", f"{status['level']} ({LEVEL_MEANINGS.get(status['level'], '')})"),
        _line("파고", status["wave_height"], "m"),
        _line("풍속", status["wind_speed"], "m/s"),
        _line("풍향", status["wind_dir_name"] and f"{status['wind_dir_name']}풍"),
        _line("수온(예측값)", status["water_temp"] and round(status["water_temp"], 1), "℃"),
        _line("기온", status["air_temp"], "℃"),
        _line("하늘", status["sky"]),
        _line("강수형태", status["rain_type"]),
        _line("강수확률", status["rain_prob"], "%"),
        _line("다음 만조", high and f"{high['at']:%H:%M}"),
        _line("다음 간조", low and f"{low['at']:%H:%M}"),
        _line("발효 중 특보", ", ".join(status["warnings"]) or "없음"),
    ]
    # A and B : A 가 비어 있으면(None) A 를, 아니면 B 를 돌려줌 → 값이 없을 때 서식 지정 오류를 피함
    values = "\n".join(line for line in lines if line is not None)

    return (
        "너는 제주 해안 실시간 현황판의 안내 문구 작성자야.\n"
        "아래 [지금 값]만 사용해서 이 지점 바다의 지금 상황을 한국어 2~3문장으로 안내해.\n"
        "\n"
        "[규칙]\n"
        f"1. 첫 문장에 등급 '{status['level']}'을 그대로 써. 등급을 바꾸거나 더 좋게/나쁘게 표현하지 마.\n"
        "2. 숫자는 [지금 값]에 있는 그대로 써. 값에 없는 내용(파도 모양, 사람 수, 내일 날씨 등)은 지어내지 마.\n"
        "3. 등급의 뜻에 맞는 행동 안내를 한 문장 넣어.\n"
        "4. 마크다운(**, #, -), 이모지, 인사말 없이 문장만 써.\n"
        "\n"
        "[지금 값]\n"
        f"{values}\n"
    )


def clean_briefing(text: str, level: str) -> str | None:
    """AI 답을 다듬고 규칙을 지켰는지 검사합니다. 규칙을 어겼으면 None (→ 기본 문장으로 대신).

    - 마크다운 기호(**, #, 줄 앞 -)를 지우고, 여러 줄·여러 칸 공백을 한 칸으로 합칩니다.
    - 검사: 등급 글자가 답 안에 그대로 있어야 합니다. ("판단은 코드" 원칙을 코드로 확인)
    """
    text = re.sub(r"[*#]", "", text)               # re.sub(패턴, 바꿀 글자, 문자열) : 패턴을 모두 바꿈
    text = re.sub(r"^\s*-\s*", "", text, flags=re.MULTILINE)  # 줄 맨 앞의 "- " 지우기 (MULTILINE: 줄마다 ^ 적용)
    text = re.sub(r"\s+", " ", text).strip()       # \s+ : 공백·줄바꿈 여러 개 → 한 칸
    if level not in text:
        return None
    if len(text) > MAX_LENGTH:
        text = text[:MAX_LENGTH].rstrip() + "…"
    return text
