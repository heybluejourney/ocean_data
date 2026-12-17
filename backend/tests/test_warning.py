# =============================================================================
# tests/test_warning.py : 특보 발표 이력 → 지금 살아 있는 특보 (services/warning.py) - DB 필요 없음
# -----------------------------------------------------------------------------
# - 창고에는 "발표 이력"만 있어서, 발표·변경·해제를 차례로 읽어야 지금 상태가 나옵니다.
# - DB 행(WeatherWarning) 대신 SimpleNamespace 로 같은 이름의 속성(issued_at, tm_seq, title)을
#   가진 가짜 행을 만들어 넣습니다. active_warnings 는 이 세 속성만 쓰기 때문입니다.
#
# [외부 라이브러리] pytest (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime
from types import SimpleNamespace  # SimpleNamespace(a=1) → 객체.a 로 읽을 수 있는 간단한 객체
from zoneinfo import ZoneInfo

# --- 외부 라이브러리 ---
import pytest

# --- 우리 프로젝트 모듈 ---
from app.services.warning import active_warnings, parse_title, warning_kind

KST = ZoneInfo("Asia/Seoul")


def row(day, hour, seq, body):
    """가짜 특보 행 하나. body 는 제목의 " / " 뒷부분 (예: "풍랑주의보 발표")"""
    return SimpleNamespace(
        issued_at=datetime(2026, 12, day, hour, 0, tzinfo=KST),
        tm_seq=seq,
        title=f"[특보] 제12-{seq}호 : 2026.12.{day}.{hour:02d}:00 / {body} (*)",
    )


@pytest.mark.parametrize(
    "name, kind",
    [("풍랑주의보", "풍랑"), ("풍랑경보", "풍랑"), ("태풍경보", "태풍"), ("강풍주의보", "강풍")],
)
def test_warning_kind(name, kind):
    assert warning_kind(name) == kind


def test_parse_title_several_parts():
    """한 제목에 가운뎃점(·)으로 여러 특보가 이어 오는 경우."""
    title = "[특보] 제12-31호 : 2026.12.14.18:00 / 강풍주의보 발표·풍랑경보 변경 (*)"
    assert parse_title(title) == [("강풍주의보", "발표"), ("풍랑경보", "변경")]


def test_parse_title_unknown_shape():
    """모양이 다른 제목은 오류 대신 빈 목록 (화면 전체가 멈추지 않게)."""
    assert parse_title("알 수 없는 제목") == []


def test_active_warnings_full_history():
    """발표 → 변경 → 해제를 차례로 읽으면 마지막에 남은 특보만 나와야 합니다."""
    history = [
        row(14, 15, 30, "풍랑주의보 발표"),
        row(14, 18, 31, "강풍주의보 발표·풍랑경보 변경"),
        row(15, 4, 32, "강풍주의보 해제"),
    ]
    assert active_warnings(history) == ["풍랑경보"]

    history.append(row(15, 10, 33, "풍랑경보 해제"))
    assert active_warnings(history) == []


def test_active_warnings_order_does_not_matter():
    """창고에서 최신순으로 꺼내 와도(거꾸로 넣어도) 결과가 같아야 합니다."""
    history = [
        row(14, 15, 30, "풍랑주의보 발표"),
        row(14, 18, 31, "강풍주의보 발표·풍랑경보 변경"),
        row(15, 4, 32, "강풍주의보 해제"),
    ]
    assert active_warnings(list(reversed(history))) == active_warnings(history) == ["풍랑경보"]


def test_middle_dot_release_is_parsed():
    """12-16 에 고친 버그: "·풍랑경보 해제" 처럼 가운뎃점 바로 뒤의 해제도 인식해야 합니다."""
    history = [
        row(14, 15, 30, "풍랑경보 발표"),
        row(15, 10, 31, "강풍주의보 발표·풍랑경보 해제"),
    ]
    assert active_warnings(history) == ["강풍주의보"]


def test_no_history():
    assert active_warnings([]) == []
