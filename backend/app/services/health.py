# =============================================================================
# services/health.py : 주방장(service) - 가게 점검표 (백엔드·DB·AI 상태)
# -----------------------------------------------------------------------------
# - 화면이 안 뜰 때 "어디가 문제인지"를 한 번에 보려고 만듭니다.
#     backend : 이 응답이 왔다는 것 자체가 서버가 켜져 있다는 뜻 → 항상 "ok"
#     db      : 실제로 DB 에 접속해 봄 (check_connection)
#     ai      : 키가 있는지 + 마지막 브리핑 때 AI 호출이 성공했는지
#               (점검할 때마다 AI 를 새로 부르면 무료 한도를 쓰므로 실제 호출은 하지 않음)
# - DB 가 꺼져 있어도 이 함수는 오류를 내지 않고 "error"와 원인을 돌려줍니다. (점검표가 같이 쓰러지면 안 되니까)
#
# [외부 라이브러리] 없음 (우리 프로젝트 모듈만 사용)
# =============================================================================

# --- 우리 프로젝트 모듈 ---
from app.common import ai_client
from app.core.config import settings
from app.core.database import check_connection
from app.services import briefing


def get_health() -> dict:
    """백엔드·DB·AI 상태를 모은 점검표. status 는 DB 까지 정상이면 "ok", 아니면 "degraded"(일부 고장)."""
    # DB: 실제 접속. 실패하면 오류 종류만 남김 (접속 주소·비밀번호는 넣지 않음)
    try:
        info = check_connection()
        db = {"status": "ok", "database": info["database"], "user": info["user"]}
    except Exception as e:  # noqa: BLE001  ← 어떤 접속 오류든 점검표에 적고 계속 진행
        db = {"status": "error", "error": type(e).__name__}

    # AI: 키 설정 여부 + 마지막 호출 결과. 아직 아무도 지점을 안 봤으면 last_call_ok 는 None
    ai = {
        "status": "ok" if settings.gemini_api_key else "no_key",
        "model": ai_client.current_model(),
        "last_call_at": briefing.last_call["at"],
        "last_call_ok": briefing.last_call["ok"],
        "last_error": briefing.last_call["error"],
        # 오늘 사용량과 한도 (호출 횟수·토큰 수). 서버를 다시 켜면 0 부터 다시 셈
        "usage_today": ai_client.usage_today(),
        # 지점별 오늘 호출 횟수 {point_id: 횟수}와 지점당 한도
        "spot_calls_today": briefing.spot_calls_today(),
        "spot_call_limit": settings.ai_daily_calls_per_spot or None,
    }

    # AI 가 안 돼도 기본 문장으로 화면은 뜨므로, 전체 상태는 DB 기준으로 정합니다.
    return {
        "status": "ok" if db["status"] == "ok" else "degraded",
        "backend": "ok",
        "db": db,
        "ai": ai,
    }
