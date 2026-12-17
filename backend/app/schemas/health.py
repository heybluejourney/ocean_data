# =============================================================================
# schemas/health.py : 영수증 양식 - 가게 점검표(GET /api/health)의 응답 모양
# -----------------------------------------------------------------------------
# - services/health.py 가 만드는 점검표 dict 를 이 양식으로 검사하고 내보냅니다.
# - 점검표는 고장(DB 꺼짐)일 때도 200 으로 응답해야 하므로,
#   DB 가 정상일 때만 있는 칸(database, user)과 고장일 때만 있는 칸(error)은 비어도 되게 둡니다.
# - API 키 값은 어느 칸에도 없습니다. (ai.status 는 키가 "있다/없다"만 알려 줌)
#
# [외부 라이브러리] pydantic 2.14.4 (schemas/status.py 참고)
# =============================================================================

# --- 기본 내장 모듈 ---
from datetime import datetime
from typing import Literal

# --- 외부 라이브러리 ---
from pydantic import BaseModel, Field


class DbHealth(BaseModel):
    """DB 접속 결과. 정상이면 database·user, 고장이면 error 만 채워집니다."""

    status: Literal["ok", "error"]
    # = None : 기본값. 이 칸이 없어도 검사를 통과하고, 응답에는 null 로 나감
    database: str | None = Field(default=None, description="접속한 DB 이름 (정상일 때)")
    user: str | None = Field(default=None, description="접속한 계정 (정상일 때)")
    error: str | None = Field(default=None, description="접속 실패 종류 (고장일 때, 비밀번호는 넣지 않음)")


class AiLimits(BaseModel):
    """AI 사용량 한도 (.env 의 AI_* 값). null 이면 제한 없음."""

    max_output_tokens: int = Field(description="답 1번의 최대 길이 (토큰)")
    daily_calls: int | None = Field(description="서버 전체 하루 호출 횟수 한도")
    daily_tokens: int | None = Field(description="서버 전체 하루 토큰 한도")


class AiUsage(BaseModel):
    """오늘 AI 사용량 (메모리에 셈, 서버를 다시 켜면 0 부터)."""

    date: str = Field(description="기준 날짜", examples=["2026-12-17"])
    calls: int = Field(description="Gemini 에 실제로 보낸 횟수 (실패 포함)")
    prompt_tokens: int = Field(description="보낸 대본의 토큰 합계")
    output_tokens: int = Field(description="받은 답의 토큰 합계")
    total_tokens: int
    blocked: int = Field(description="한도 때문에 보내지 않고 막은 횟수")
    limits: AiLimits


class AiHealth(BaseModel):
    """AI(Gemini) 상태. 점검할 때 AI 를 새로 부르지 않고, 마지막 브리핑 때의 결과를 보여 줍니다."""

    status: Literal["ok", "no_key"] = Field(description="키가 있으면 ok")
    model: str = Field(description="쓰는 모델 이름")
    last_call_at: datetime | None = Field(description="마지막으로 AI 를 부른 시각. 아직 없으면 null")
    last_call_ok: bool | None = Field(description="마지막 호출이 성공했는지")
    last_error: str | None = Field(description="마지막 실패 원인")
    usage_today: AiUsage
    spot_calls_today: dict[str, int] = Field(description="지점별 오늘 호출 횟수 {point_id: 횟수}")
    spot_call_limit: int | None = Field(description="지점 1곳의 하루 호출 한도. null 이면 제한 없음")


class Health(BaseModel):
    """백엔드·DB·AI 점검표."""

    status: Literal["ok", "degraded"] = Field(description="DB 까지 정상이면 ok, 아니면 degraded")
    backend: Literal["ok"] = Field(description="이 응답이 왔다면 서버는 켜져 있음")
    db: DbHealth
    ai: AiHealth
