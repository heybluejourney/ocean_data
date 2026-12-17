# =============================================================================
# tests/test_recommend.py : 방향 추천 (POST /api/regions/recommend) 테스트
# -----------------------------------------------------------------------------
# - 1) 방향 나누기   : 실제 지점 좌표가 생각한 방향(동·서·남·북)으로 나뉘는지
# - 2) 점수         : 활동별 적합도, 금지 지점 0점, 값이 비었을 때
# - 3) 방향별 집계   : 1등 방향, 모두 금지일 때, 제외 지점, 없는 지점 이름
# - 4) API          : 가짜 지점 목록으로 POST 요청 → 200 / 422 (DB 없이 돔)
# - 5) 실제 DB       : 진짜 24곳으로 한 번 (DB 가 꺼져 있으면 건너뜀)
#
# [외부 라이브러리] pytest, httpx (설치·버전은 conftest.py 참고)
# =============================================================================

# --- 외부 라이브러리 ---
import pytest
from fastapi.testclient import TestClient

# --- 우리 프로젝트 모듈 ---
from app.core.database import get_db
from app.main import app
from app.services import recommend as rec
from app.services import status as status_service


def make_spot(name, lat, lon, level="좋음", wave=0.3, wind=3.0, stale=False) -> dict:
    """get_all_spots() 한 줄과 같은 모양의 가짜 지점."""
    return {"spot": name, "point_id": f"test_{name}", "city": "제주시", "latitude": lat, "longitude": lon,
            "level": level, "water_temp": 18.0, "wave_height": wave, "wind_speed": wind, "stale": stale}


# 방향마다 실제 지점 좌표 하나씩 (DB 의 coast_point 값)
EAST = (33.492780, 126.951628)   # 우도면 천진항
WEST = (33.393529, 126.238468)   # 협재해수욕장
SOUTH = (33.244000, 126.411000)  # 중문
NORTH = (33.517967, 126.528205)  # 탑동서부두 (추천에서는 빠지는 지점이지만, 여기서는 좌표만 빌려 씀)


# -----------------------------------------------------------------------------
# 1) 방향 나누기
# -----------------------------------------------------------------------------
# @pytest.mark.parametrize : 같은 테스트를 값만 바꿔 여러 번 돌림 (표의 한 줄 = 테스트 한 번)
@pytest.mark.parametrize("lat, lon, expected", [
    (*EAST, "동"),
    (33.326000, 126.839000, "동"),   # 표선
    (*WEST, "서"),
    (33.468000, 126.309000, "서"),   # 애월
    (*SOUTH, "남"),
    (33.238000, 126.336000, "서"),   # 화순금모래: 남쪽 바닷가지만 한라산에서 보면 서남서(약 217도) → 서
                                     #   제주에서도 안덕면(화순)은 보통 "서부"로 부름
    (*NORTH, "북"),
    (33.945045, 126.312640, "북"),   # 추자면 묵리항 (멀리 떨어진 섬이라도 각도로는 북쪽)
])
def test_direction_of_real_spots(lat, lon, expected):
    assert rec.direction_of(lat, lon) == expected


def test_direction_boundaries():
    """정확히 동·서·남·북 축 위의 점."""
    assert rec.direction_of(rec.HALLASAN_LAT, rec.HALLASAN_LON + 0.3) == "동"
    assert rec.direction_of(rec.HALLASAN_LAT, rec.HALLASAN_LON - 0.3) == "서"
    assert rec.direction_of(rec.HALLASAN_LAT + 0.3, rec.HALLASAN_LON) == "북"
    assert rec.direction_of(rec.HALLASAN_LAT - 0.3, rec.HALLASAN_LON) == "남"


# -----------------------------------------------------------------------------
# 2) 점수
# -----------------------------------------------------------------------------
def test_wave_fit():
    assert rec.wave_fit(0.3, 0.0, 0.5) == 100         # 범위 안
    assert rec.wave_fit(0.7, 0.0, 0.5) == pytest.approx(80)  # 0.2m 넘음 → -20 (approx : 소수 오차 허용 비교)
    assert rec.wave_fit(0.5, 0.8, 1.4) == pytest.approx(70)  # 0.3m 모자람 → -30
    assert rec.wave_fit(5.0, 0.0, 0.5) == 0           # 0 아래로 안 내려감
    assert rec.wave_fit(None, 0.0, 0.5) == rec.UNKNOWN_FIT


def test_wind_fit():
    assert rec.wind_fit(5.0, 5.0) == 100              # 최대 풍속 "이하"면 100
    assert rec.wind_fit(7.0, 5.0) == 60               # 2m/s 넘음 → -40
    assert rec.wind_fit(30.0, 5.0) == 0
    assert rec.wind_fit(None, 5.0) == rec.UNKNOWN_FIT


def test_score_spot_good_beach():
    """좋음 + 해수욕에 딱 맞는 값 → 만점."""
    result = rec.score_spot(make_spot("A", *WEST, level="좋음", wave=0.3, wind=3.0), "해수욕")
    assert result == {"spot": "A", "direction": "서", "level": "좋음",
                      "wave_height": 0.3, "wind_speed": 3.0, "score": 100.0, "eligible": True}


def test_banned_spot_is_zero_for_every_activity():
    """안전 규칙: 금지 지점은 서핑이라도 0점, 추천 대상 아님."""
    spot = make_spot("A", *EAST, level="금지", wave=1.0, wind=6.0)  # 서핑에 딱 맞는 파도지만 특보 중
    for activity in rec.ACTIVITY_RULES:
        result = rec.score_spot(spot, activity)
        assert result["score"] == 0 and result["eligible"] is False


def test_surfing_prefers_waves():
    """같은 등급이라도 서핑은 파도가 있는 곳, 해수욕은 잔잔한 곳이 점수가 높아야 합니다."""
    calm = make_spot("잔잔", *EAST, level="현장확인필요", wave=0.2, wind=4.0)
    wavy = make_spot("파도", *WEST, level="현장확인필요", wave=1.1, wind=6.0)
    assert rec.score_spot(wavy, "서핑")["score"] > rec.score_spot(calm, "서핑")["score"]
    assert rec.score_spot(calm, "해수욕")["score"] > rec.score_spot(wavy, "해수욕")["score"]


def test_score_with_missing_values():
    """파고·풍속이 비어도 오류 없이 중간 적합도(50)로 계산."""
    result = rec.score_spot(make_spot("A", *NORTH, level="현장확인필요", wave=None, wind=None), "낚시")
    assert result["score"] == 50 * rec.LEVEL_WEIGHT + 50 * rec.FIT_WEIGHT  # 30 + 20 = 50


# -----------------------------------------------------------------------------
# 3) 방향별 집계
# -----------------------------------------------------------------------------
def four_spots() -> list[dict]:
    """서쪽만 좋음, 나머지는 덜 좋은 가짜 4곳."""
    return [
        make_spot("동1", *EAST, level="현장확인필요", wave=0.8, wind=6.0),
        make_spot("서1", *WEST, level="좋음", wave=0.3, wind=3.0),
        make_spot("남1", *SOUTH, level="위험", wave=1.8, wind=11.0),
        make_spot("북1", *NORTH, level="금지", wave=2.5, wind=14.0),
    ]


def test_recommend_best_direction():
    result = rec.recommend(four_spots(), "해수욕")
    assert result["best"] == "서"
    assert result["activity"] == "해수욕"
    assert "서쪽" in result["reason"] and "서1" in result["reason"]
    assert [r["direction"] for r in result["regions"]][0] == "서"
    assert len(result["regions"]) == 4                   # 동·서·남·북 모두 결과에 있음
    north = next(r for r in result["regions"] if r["direction"] == "북")  # next(...) : 조건에 맞는 첫 번째
    assert north["score"] is None and north["best_spot"] is None  # 금지뿐이라 점수 없음
    assert north["level_counts"] == {"금지": 1}
    assert result["regions"][-1]["direction"] == "북"    # 점수 없는 방향은 맨 뒤


def test_recommend_region_average():
    """방향 점수 = 추천 대상(금지 아님) 지점들의 평균. 금지 지점은 평균에 넣지 않음."""
    spots = [
        make_spot("서1", *WEST, level="좋음", wave=0.3, wind=3.0),        # 100점
        make_spot("서2", 33.468, 126.309, level="현장확인필요", wave=0.3, wind=3.0),  # 30 + 40 = 70점
        make_spot("서3", 33.449, 126.305, level="금지"),                  # 평균에서 빠짐
    ]
    west = rec.recommend(spots, "해수욕")["regions"][0]
    assert west["direction"] == "서"
    assert west["score"] == 85.0
    assert (west["spot_count"], west["eligible_count"]) == (3, 2)
    assert [s["spot"] for s in west["spots"]] == ["서1", "서2", "서3"]   # 점수 높은 순


def test_recommend_all_banned():
    spots = [make_spot(f"금지{i}", *pos, level="금지") for i, pos in enumerate([EAST, WEST, SOUTH, NORTH])]
    result = rec.recommend(spots, "산책")
    assert result["best"] is None
    assert "금지" in result["reason"]


def test_recommend_exclude_spots():
    """좋은 서쪽 지점을 빼면 1등이 바뀌어야 합니다."""
    result = rec.recommend(four_spots(), "해수욕", exclude_spots=["서1"])
    assert result["best"] == "동"
    west = next(r for r in result["regions"] if r["direction"] == "서")
    assert west["spot_count"] == 0 and west["score"] is None


def test_recommend_exclude_everything():
    names = [s["spot"] for s in four_spots()]
    result = rec.recommend(four_spots(), "해수욕", exclude_spots=names)
    assert result["best"] is None
    assert "제외" in result["reason"]


def test_recommend_unknown_spot():
    with pytest.raises(rec.UnknownSpotError) as info:  # pytest.raises : 이 블록에서 그 오류가 나야 통과
        rec.recommend(four_spots(), "해수욕", exclude_spots=["없는지점", "서1"])
    assert info.value.names == ["없는지점"]


def test_recommend_stale_flag():
    spots = four_spots()
    assert rec.recommend(spots, "해수욕")["stale"] is False
    spots[0]["stale"] = True
    assert rec.recommend(spots, "해수욕")["stale"] is True
    assert rec.recommend(spots, "해수욕", exclude_spots=["동1"])["stale"] is False  # 뺀 지점은 안 셈


@pytest.mark.parametrize("name, expected", [
    ("우도면 천진항", True),          # 낱말이 "항"으로 끝남
    ("판포리 포구", True),            # "포구"가 들어 있음
    ("김녕리 포구 해안도로", True),
    ("추자면사무소 옥상", True),      # "추자"로 시작
    ("곽지해수욕장 상황실", False),   # "상황실"의 "황"은 "항"이 아님
    ("탑동서부두", True),             # "부두"가 들어 있음
    ("협재해수욕장", False),
])
def test_is_auto_excluded(name, expected):
    assert rec.is_auto_excluded(name) is expected


def test_recommend_auto_excludes_ports_and_chuja():
    """항·포구·부두·추자도는 손님이 적지 않아도 빠지고, 응답의 auto_excluded 에 이름이 나옵니다."""
    spots = four_spots() + [
        make_spot("판포리 포구", *WEST, level="좋음", wave=0.1, wind=1.0),   # 아주 좋아도 빠져야 함
        make_spot("추자면 묵리항", 33.945, 126.313, level="좋음", wave=0.1, wind=1.0),
    ]
    result = rec.recommend(spots, "해수욕")
    assert result["auto_excluded"] == ["추자면 묵리항", "판포리 포구"]   # 이름 순
    all_spots = [s["spot"] for r in result["regions"] for s in r["spots"]]
    assert "판포리 포구" not in all_spots and "추자면 묵리항" not in all_spots
    assert result == {**rec.recommend(four_spots(), "해수욕"), "auto_excluded": result["auto_excluded"]}
    # {**딕셔너리, 키: 값} : 딕셔너리를 펼쳐 복사하고 한 칸만 바꿈 → 자동 제외 말고는 결과가 같아야 함


def test_recommend_exclude_auto_excluded_name_is_ok():
    """자동으로 빠지는 지점을 손님이 또 적어도 오류가 아님 (있는 지점이므로)."""
    spots = four_spots() + [make_spot("판포리 포구", *WEST)]
    assert rec.recommend(spots, "해수욕", exclude_spots=["판포리 포구"])["best"] == "서"


def test_recommend_is_deterministic():
    """같은 값이면 언제나 같은 결과 (AI 를 쓰지 않는 이유)."""
    assert rec.recommend(four_spots(), "서핑") == rec.recommend(four_spots(), "서핑")


# -----------------------------------------------------------------------------
# 4) API (가짜 지점 목록, DB 없이)
# -----------------------------------------------------------------------------
@pytest.fixture
def fake_client(monkeypatch):
    """get_all_spots 를 가짜 4곳으로 바꾸고, DB 출입증(get_db)도 가짜로 바꾼 테스트 손님."""
    monkeypatch.setattr(status_service, "get_all_spots", lambda db, now=None: four_spots())
    # dependency_overrides : Depends(get_db) 대신 다른 함수를 쓰게 함 → DB 가 꺼져 있어도 됨
    app.dependency_overrides[get_db] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()  # 다른 테스트에 영향이 없도록 원래대로


def test_api_recommend(fake_client):
    # json=... : body 에 JSON 으로 담아 보냄 (POST 주문서)
    response = fake_client.post("/api/regions/recommend", json={"activity": "해수욕"})
    assert response.status_code == 200
    body = response.json()
    assert body["best"] == "서"
    assert set(body) == {"activity", "best", "reason", "stale", "auto_excluded", "regions"}
    assert body["auto_excluded"] == []                    # 가짜 4곳에는 항·포구·부두·추자도가 없음
    assert set(body["regions"][0]) == {"direction", "score", "spot_count", "eligible_count",
                                       "level_counts", "best_spot", "spots"}


def test_api_recommend_default_body(fake_client):
    """body 를 {} 로 보내면 기본값(해수욕, 제외 없음)."""
    response = fake_client.post("/api/regions/recommend", json={})
    assert response.status_code == 200
    assert response.json()["activity"] == "해수욕"


@pytest.mark.parametrize("body", [
    {"activity": "스키"},                     # 모르는 활동
    {"exclude_spots": "서1"},                 # 목록이 아니라 글자
    {"exclude_spots": ["x"] * 25},           # 24개 초과
])
def test_api_recommend_invalid_body(fake_client, body):
    """양식에 안 맞는 주문서는 함수에 들어가기 전에 FastAPI 가 422 로 돌려보냅니다."""
    assert fake_client.post("/api/regions/recommend", json=body).status_code == 422


def test_api_recommend_unknown_spot(fake_client):
    response = fake_client.post("/api/regions/recommend", json={"exclude_spots": ["없는지점"]})
    assert response.status_code == 422
    assert "없는지점" in response.json()["detail"]


def test_api_recommend_get_not_allowed(fake_client):
    """POST 전용 주소. GET 으로 부르면 추천 결과가 나오면 안 됩니다.

    - 원래 FastAPI 는 405(허용되지 않은 방법)를 돌려주지만, 이 앱은 main.py 에서 화면 파일을
      "/" 에 연결(app.mount)해 두어서, GET 요청은 화면 쪽이 받아 404(그런 파일 없음)가 됩니다.
    """
    assert fake_client.get("/api/regions/recommend").status_code in (404, 405)


def test_cors_allows_post_from_live_server():
    """5500번(Live Server) 화면이 POST 를 보내기 전에 묻는 허가 요청(preflight)이 통과해야 합니다.

    - 브라우저는 JSON body 를 보내는 POST 전에 OPTIONS 요청으로 "이 방법(POST) 써도 돼요?"를 먼저 물어요.
    - main.py 의 allow_methods 에 POST 가 없으면 여기서 400 이 나고, 브라우저는 진짜 요청을 보내지 않아요.
    """
    response = TestClient(app).options("/api/regions/recommend", headers={
        "Origin": "http://localhost:5500",                 # 어느 화면에서 왔나
        "Access-Control-Request-Method": "POST",           # 어떤 방법을 쓰고 싶나
        "Access-Control-Request-Headers": "content-type",  # 어떤 머리말을 붙이고 싶나
    })
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]


def test_docs_show_recommend():
    """/docs 에 요청 양식(RecommendRequest)과 응답 양식(RecommendResult)이 보여야 합니다."""
    spec = TestClient(app).get("/openapi.json").json()
    post = spec["paths"]["/api/regions/recommend"]["post"]
    assert post["requestBody"]["content"]["application/json"]["schema"]["$ref"].endswith("/RecommendRequest")
    assert post["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("/RecommendResult")


# -----------------------------------------------------------------------------
# 5) 실제 DB 24곳
# -----------------------------------------------------------------------------
@pytest.mark.db
def test_api_recommend_real_db(db_session):
    """진짜 24곳으로 계산. 값은 그때그때 달라서 모양과 개수만 확인합니다."""
    response = TestClient(app).post("/api/regions/recommend", json={"activity": "산책"})
    assert response.status_code == 200
    body = response.json()
    assert len(body["auto_excluded"]) == 11                              # 항·포구·부두·추자도 11곳
    assert sum(r["spot_count"] for r in body["regions"]) == 13           # 남은 13곳이 모두 어느 방향엔가 들어감
    assert {r["direction"] for r in body["regions"]} == {"동", "서", "남", "북"}
    assert all(r["spot_count"] > 0 for r in body["regions"])             # 빈 방향이 없음


# 실제 24곳 중 자동으로 빠지는 11곳 (12-17 결정: 항·포구·부두는 모두, 추자도는 일단 모두)
REAL_AUTO_EXCLUDED = {
    "우도면 천진항", "우도면 하우목동항",                              # 항
    "김녕리 포구 해안도로", "월정리 포구 해안도로", "판포리 포구", "하귀가문동 포구 입구",  # 포구
    "탑동서부두",                                                      # 부두
    "추자면 묵리항", "추자면 신양항", "추자면 예초항", "추자면사무소 옥상",  # 추자도
}


@pytest.mark.db
def test_auto_excluded_real_spots(db_session):
    """실제 지점 이름에 규칙을 적용했을 때 딱 이 11곳만 빠져야 합니다. (지점 이름이 바뀌면 알 수 있게)"""
    from app.repositories import point_repo
    names = {p.name for p in point_repo.find_all(db_session)}
    assert {n for n in names if rec.is_auto_excluded(n)} == REAL_AUTO_EXCLUDED


@pytest.mark.db
def test_real_spot_directions(db_session):
    """추천에 쓰는 13곳의 방향 배치를 고정해 둡니다. (지점 추가·좌표 수정 시 알 수 있게)"""
    from app.repositories import point_repo
    counts = {}
    for p in point_repo.find_all(db_session):
        if rec.is_auto_excluded(p.name):
            continue  # continue : 이번 차례는 건너뛰고 다음 지점으로
        d = rec.direction_of(float(p.latitude), float(p.longitude))
        counts[d] = counts.get(d, 0) + 1
    # 동: 신양섭지·표선·평대 / 서: 화순·곽지·애월·협재 / 남: 중문 / 북: 도두봉·동한두기·삼양·이호·함덕
    assert counts == {"동": 3, "서": 4, "남": 1, "북": 5}
