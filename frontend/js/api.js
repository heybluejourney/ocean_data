// =============================================================================
// js/api.js : 홀 직원 1 - 카운터(백엔드 API)에 주문 넣기
// -----------------------------------------------------------------------------
// - 이 파일은 "주문하고 JSON 을 받아 오는 일"만 합니다. 화면에 그리는 일은 app.js 가 합니다.
// - 주문서 = 주소. 예) /api/status?spot=애월
// - fetch(주소) : 브라우저에 들어 있는 "HTTP 요청 보내기" 함수 (설치 필요 없음)
// - async / await : 응답을 기다리는 동안 화면이 멈추지 않게 하는 문법
//     async function → 기다릴 일이 있는 함수,  await → "이 줄의 응답이 올 때까지 기다렸다가 다음 줄"
// =============================================================================

// 카운터 주소
//   - 백엔드 서버가 화면도 같이 열어 줬다면 같은 주소라서 "" (앞부분 생략). 포트가 8000 이 아니어도 됨
//   - Live Server(5500번)로 열었거나 파일을 더블클릭해서 열었다면(file:) 카운터는 8000번이라 주소를 다 써야 함
//     (main.py 의 CORS 허가 필요)
//   location.port : 지금 화면을 연 주소의 포트 번호 (글자),  location.protocol : "http:" 또는 "file:"
//   ※ 처음엔 "8000번이 아니면 8000번으로"라고 썼다가, 8765번으로 시험할 때 요청이 엉뚱한 곳으로 가서 고침 (12-16)
const OPENED_ELSEWHERE = location.protocol === "file:" || location.port === "5500";
const API_BASE = OPENED_ELSEWHERE ? "http://localhost:8000" : "";

/**
 * 주문 공통 함수: 주소(path)로 GET 요청을 보내고 JSON 을 돌려줍니다.
 * 실패하면 Error 를 던집니다 → 부르는 쪽(app.js)이 try/catch 로 잡아서 안내 문구를 보여 줌
 */
async function request(path) {
  const res = await fetch(API_BASE + path);
  if (!res.ok) {
    // res.ok : 상태 코드가 200~299 면 true. 404·422·500 이면 false
    // 서버가 {"detail": "없는 지점입니다: 부산"} 처럼 이유를 주면 그 문장을 오류 메시지로 씀
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch (e) {
      // 응답이 JSON 이 아니면 상태 코드만 씀
    }
    throw new Error(detail);
  }
  return res.json(); // 응답 본문(JSON 글자) → 자바스크립트 객체
}

// 메뉴별 주문 함수 (note/2.router.md 메뉴판)
function getSpots() {
  return request("/api/spots"); // 지점 24곳 요약
}

function getStatus(spot) {
  // encodeURIComponent : "애월" 같은 한글·띄어쓰기를 주소에 넣을 수 있는 글자(%EC%95%A0…)로 바꿈
  return request(`/api/status?spot=${encodeURIComponent(spot)}`);
}

function getWarnings() {
  return request("/api/warnings"); // 지금 살아 있는 특보·태풍
}

function getHealth() {
  return request("/api/health"); // 서버·DB·AI 점검표
}
