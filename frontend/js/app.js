// =============================================================================
// js/app.js : 홀 직원 2 - 받아 온 요리(JSON)를 화면에 차리기
// -----------------------------------------------------------------------------
// - 하는 일
//     1) 처음 열면 특보 띠·지점 카드·점검표를 한 번에 그림           → refreshAll()
//     2) 카드를 누르면 그 지점의 자세한 상태와 AI 브리핑을 오른쪽에    → openDetail()
//     3) 5분마다 다시 주문해서 새 값으로 바꿔 그림                     → setInterval
// - 서버에서 받은 글자는 항상 textContent 로 넣습니다. (innerHTML 은 쓰지 않음)
//     innerHTML 은 글자를 HTML 로 해석해서, 이상한 글자가 오면 화면이 깨지거나 스크립트가 실행될 수 있음
//     textContent 는 글자를 "그냥 글자"로만 넣어서 안전함
// - api.js 의 getSpots·getStatus·getWarnings·getHealth 를 씁니다. (index.html 에서 먼저 불러옴)
// =============================================================================

const REFRESH_MS = 5 * 60 * 1000; // 자동 갱신 간격: 5분 (setInterval 은 밀리초 단위, 1초 = 1000)

// 등급 → CSS 클래스 이름 (css/style.css 에서 색을 정함)
const LEVEL_CLASS = {
  "금지": "level-ban",
  "위험": "level-danger",
  "현장확인필요": "level-check",
  "좋음": "level-good",
};

// 신선도 항목 이름 → 화면에 보일 말 (services/status.py 의 SOURCE_LABELS 와 같게)
const SOURCE_LABELS = {
  short_forecast: "단기예보",
  weather_warning: "기상특보",
  roms_forecast: "예측 수온",
  tidebed_prediction: "예측 조위",
  tide_forecast: "만조·간조",
};

let selectedSpot = null; // 지금 오른쪽에 펼쳐 둔 지점 이름 (자동 갱신 때 같이 새로 그리려고)

// -----------------------------------------------------------------------------
// 작은 도우미 함수들
// -----------------------------------------------------------------------------

/** 요소 만들기 도우미. el("p", "temp", "17.3℃") → <p class="temp">17.3℃</p> */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text; // 글자는 textContent 로만
  return node;
}

/** 숫자 + 단위. 값이 없으면 "-". 예) fmt(17.27, "℃", 1) → "17.3℃" */
function fmt(value, unit = "", digits) {
  if (value === null || value === undefined) return "-";
  const num = digits === undefined ? value : value.toFixed(digits); // toFixed(1) : 소수점 1자리 글자로
  return `${num}${unit}`;
}

/** "2026-12-16T17:00:00+09:00" → "17:00". 날짜가 오늘이 아니면 "12-17 02:42" */
function fmtTime(iso) {
  if (!iso) return "-";
  const d = new Date(iso); // 시간대가 붙은 글자 → 날짜 객체 (브라우저의 한국 시간으로 보여 줌)
  const hm = d.toLocaleTimeString("ko-KR", { hour: "2-digit", minute: "2-digit", hour12: false });
  const sameDay = d.toDateString() === new Date().toDateString();
  if (sameDay) return hm;
  const md = `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  return `${md} ${hm}`; // getMonth() 는 0부터 시작이라 +1, padStart(2,"0") : 한 자리면 앞에 0
}

/** 등급 배지 <span class="badge level-check">현장확인필요</span> */
function levelBadge(level) {
  return el("span", `badge ${LEVEL_CLASS[level] || ""}`, level);
}

// -----------------------------------------------------------------------------
// 1) 특보 띠
// -----------------------------------------------------------------------------
function renderWarnings(data) {
  const bar = document.getElementById("warning-bar");
  const names = [...data.active, ...data.typhoons.map((t) => `태풍 ${t.name || ""}`.trim())];
  // [...a, ...b] : 두 배열을 펼쳐서 하나로 합치기 (전개 문법)
  if (names.length === 0) {
    bar.hidden = true; // 특보가 없으면 띠를 숨김
    return;
  }
  bar.replaceChildren(el("strong", null, "⚠ 발효 중 특보 "), el("span", null, names.join(" · ")));
  // replaceChildren(...) : 안에 있던 것을 지우고 새 요소들로 바꿔 넣기
  if (data.stale) bar.append(el("span", "stale-note", " (특보 자료가 최신이 아닐 수 있어요)"));
  bar.hidden = false;
}

// -----------------------------------------------------------------------------
// 2) 지점 카드 목록 (행정시별로 묶어서)
// -----------------------------------------------------------------------------
// 권역(지역 묶음) 순서: 지점이 많은 제주시 → 서귀포시 → 우도 → 추자도 (12-16 결정)
const REGION_ORDER = ["제주시", "서귀포시", "우도", "추자도"];

// 열어 둔 권역 이름 모음. Set : 같은 값이 두 번 들어가지 않는 모음 (add·delete·has)
//   5분마다 다시 그려도 열어 둔 권역은 그대로 열려 있게 기억해 둠
const openRegions = new Set();

/** 지점의 권역. 우도·추자도는 데이터상 행정시가 "제주시"라서 지점 이름으로 골라냄
 *  (CCTV 이름이 "우도면 천진항", "추자면 묵리항"처럼 시작함) */
function regionOf(spot) {
  if (spot.spot.startsWith("우도")) return "우도";   // startsWith : 그 글자로 시작하는지
  if (spot.spot.startsWith("추자")) return "추자도";
  return spot.city; // 나머지는 행정시 그대로 (제주시 / 서귀포시)
}

function renderSpots(spots) {
  renderSummary(spots);
  const list = document.getElementById("spot-list");
  list.replaceChildren(); // 비우기

  // 권역별로 묶기: { "제주시": [...], "서귀포시": [...], "우도": [...], "추자도": [...] }
  const byRegion = {};
  for (const spot of spots) {
    (byRegion[regionOf(spot)] ||= []).push(spot); // ||= : 비어 있으면 [] 를 넣고, 그 배열에 push
  }

  // 주소에 #지점이름 이 있으면 그 지점의 권역은 처음부터 열어 둠
  const selected = spots.find((s) => s.spot === selectedSpot); // find : 조건에 맞는 첫 번째 것
  if (selected) openRegions.add(regionOf(selected));

  for (const region of REGION_ORDER) {
    const items = byRegion[region];
    if (!items) continue; // 그 권역에 지점이 없으면 건너뜀
    list.append(regionSection(region, items));
  }
}

/** 권역 하나 = 토글 버튼 + 카드 묶음. 버튼을 누를 때마다 카드 묶음이 열리고 닫힘 */
function regionSection(region, items) {
  const section = el("section", "region");
  const isOpen = openRegions.has(region);

  // 토글 버튼: [▸ 제주시 14곳  ● 현장확인필요 14]
  //   aria-expanded : 화면 낭독기에 "지금 열렸는지"를 알려 주는 속성 (true/false)
  const toggle = el("button", "region-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", String(isOpen));
  const title = el("span", "region-title");
  title.append(el("span", "region-arrow", "▸"), el("span", "region-name", region), el("span", "region-count", `${items.length}곳`));
  toggle.append(title, regionLevels(items));

  // 카드 묶음: 닫혀 있으면 hidden
  const grid = el("div", "grid");
  grid.hidden = !isOpen;
  for (const spot of items) grid.append(spotCard(spot));

  toggle.addEventListener("click", () => {
    const nowOpen = grid.hidden; // 지금 숨겨져 있으면 → 열 차례
    grid.hidden = !nowOpen;
    toggle.setAttribute("aria-expanded", String(nowOpen));
    if (nowOpen) openRegions.add(region);
    else openRegions.delete(region);
  });

  section.append(toggle, grid);
  return section;
}

/** 권역 안 등급별 지점 수. 예) ● 좋음 2  ● 현장확인필요 12 (버튼을 열지 않아도 상태를 알 수 있게) */
function regionLevels(items) {
  const box = el("span", "region-levels");
  for (const level of Object.keys(LEVEL_CLASS)) {
    const count = items.filter((s) => s.level === level).length;
    if (count === 0) continue;
    const tag = el("span", `region-level ${LEVEL_CLASS[level]}`);
    tag.append(el("span", "dot"), el("span", null, `${level} ${count}`));
    box.append(tag);
  }
  return box;
}

/** 머리말의 등급별 지점 수 요약. 예) [좋음 4] [현장확인필요 20] (0곳인 등급은 안 보여 줌) */
function renderSummary(spots) {
  const box = document.getElementById("summary");
  box.replaceChildren();
  for (const level of Object.keys(LEVEL_CLASS)) {
    // filter(...).length : 조건에 맞는 것만 남긴 배열의 길이 = 개수
    const count = spots.filter((s) => s.level === level).length;
    if (count === 0) continue; // continue : 이번 반복은 건너뛰고 다음으로
    const chip = el("span", `chip ${LEVEL_CLASS[level]}`);
    chip.append(el("span", "dot"), el("span", null, level), el("strong", null, String(count)));
    box.append(chip);
  }
}

/** 지점 카드 하나 (누르면 오른쪽에 자세히). 키보드로도 누를 수 있게 button 으로 만듦 */
function spotCard(spot) {
  const card = el("button", `card ${LEVEL_CLASS[spot.level] || ""}`);
  card.type = "button";
  if (spot.spot === selectedSpot) card.classList.add("selected");

  const head = el("div", "card-head");
  head.append(el("span", "card-name", spot.spot), levelBadge(spot.level));

  // 수온은 크게 (카드에서 가장 먼저 눈에 들어오게), 파고·풍속은 그 옆에 작게
  const body = el("div", "card-body");
  const temp = el("div", "card-temp");
  temp.append(el("span", "temp-num", fmt(spot.water_temp, "", 1)), el("span", "temp-unit", "℃"));
  const values = el("div", "card-values");
  values.append(
    el("span", null, `파고 ${fmt(spot.wave_height, "m")}`),
    el("span", null, `풍속 ${fmt(spot.wind_speed, "m/s")}`),
  );
  body.append(temp, values);
  card.append(head, body);
  if (spot.stale) card.append(el("span", "stale-tag", "최신 아님"));

  // 카드를 누르면 → 선택 표시를 옮기고 오른쪽에 자세히
  card.addEventListener("click", () => {
    document.querySelectorAll(".card.selected").forEach((c) => c.classList.remove("selected"));
    card.classList.add("selected");
    // 주소 끝에 #지점이름 을 붙여 둠 → 이 주소를 즐겨찾기하거나 새로고침해도 같은 지점이 열림
    history.replaceState(null, "", `#${encodeURIComponent(spot.spot)}`);
    openDetail(spot.spot);
  });
  return card;
}

// -----------------------------------------------------------------------------
// 3) 오른쪽 자세히 보기 + AI 브리핑
// -----------------------------------------------------------------------------
async function openDetail(spotName) {
  selectedSpot = spotName;
  const box = document.getElementById("detail");
  // 처음 여는 지점이면 "불러오는 중" 표시 (AI 문장을 처음 만들 때 2~3초 걸릴 수 있음)
  if (box.dataset.spot !== spotName) {
    box.replaceChildren(el("h2", null, spotName), el("p", "muted", "불러오는 중… (안내 문장을 처음 만들 때는 몇 초 걸려요)"));
    box.dataset.spot = spotName; // data-spot 속성: 지금 이 상자가 어떤 지점을 보여 주는지 기록
  }
  try {
    const s = await getStatus(spotName);
    if (selectedSpot !== spotName) return; // 기다리는 사이 다른 지점을 눌렀으면 그리지 않음
    renderDetail(s);
  } catch (e) {
    box.replaceChildren(el("h2", null, spotName), el("p", "error", `불러오지 못했어요: ${e.message}`));
  }
}

function renderDetail(s) {
  const box = document.getElementById("detail");

  // 상세 머리: 지점 이름 + 등급, 그 아래 행정시와 크게 쓴 수온
  const head = el("div", `detail-head ${LEVEL_CLASS[s.level] || ""}`);
  const title = el("div", "detail-title");
  title.append(el("h2", null, s.spot), levelBadge(s.level));
  const temp = el("div", "detail-temp");
  temp.append(el("span", "temp-num", fmt(s.water_temp, "", 1)), el("span", "temp-unit", "℃"),
    el("span", "temp-note", `${s.city} · 바다 수온 (${s.water_temp_type})`));
  head.append(title, temp);

  // 브리핑: AI 문장인지 기본 문장인지 작은 글씨로 표시
  const brief = el("div", `briefing ${LEVEL_CLASS[s.level] || ""}`);
  brief.append(el("p", null, s.briefing), el("small", "muted", s.briefing_source === "AI" ? "AI 안내 (Gemini)" : "기본 안내 문장"));

  // 값 표: [이름, 값] 목록 → <dl> (정의 목록: 이름 dt + 값 dd)
  const wind = s.wind_speed === null ? "-" : `${fmt(s.wind_speed, "m/s")}${s.wind_dir_name ? ` (${s.wind_dir_name}풍)` : ""}`;
  const station = s.tide_station ? ` · ${s.tide_station} 관측소 기준` : "";
  const rows = [
    ["파고", fmt(s.wave_height, "m")],
    ["바람", wind],
    ["기온", fmt(s.air_temp, "℃")],
    ["하늘 · 강수", `${s.sky || "-"} · ${s.rain_type || "-"} (확률 ${fmt(s.rain_prob, "%")})`],
    ["지금 조위 (예측)", fmt(s.tide_level, "cm")],
    ["다음 만조", s.next_high_tide ? `${fmtTime(s.next_high_tide.at)} (${fmt(s.next_high_tide.level, "cm")})${station}` : "-"],
    ["다음 간조", s.next_low_tide ? `${fmtTime(s.next_low_tide.at)} (${fmt(s.next_low_tide.level, "cm")})${station}` : "-"],
    ["발효 중 특보", s.warnings.length ? s.warnings.join(", ") : "없음"],
  ];
  const dl = el("dl", "values");
  for (const [name, value] of rows) {
    const dd = el("dd", null, value);
    // 바람 줄에는 바람이 "불어 가는" 방향 화살표를 붙임
    //   풍향(wind_dir)은 바람이 "불어오는" 쪽 각도라서 180도를 더해 반대쪽을 가리키게 함
    //   style.transform = rotate(각도deg) : 요소를 시계 방향으로 돌리는 CSS
    if (name === "바람" && s.wind_dir !== null) {
      const arrow = el("span", "wind-arrow", "↑");
      arrow.style.transform = `rotate(${(s.wind_dir + 180) % 360}deg)`;
      arrow.title = `${s.wind_dir_name}풍 (바람이 화살표 방향으로 불어요)`;
      dd.prepend(arrow); // prepend : 맨 앞에 넣기
    }
    dl.append(el("dt", null, name), dd);
  }

  // 신선도: 최신이 아닌 자료가 있으면 이름과 마지막 수집 시각
  const foot = el("div", "detail-foot muted");
  foot.append(el("p", null, `예보 기준 ${fmtTime(s.forecast_at)} · 화면 기준 ${fmtTime(s.base_time)}`));
  const staleItems = Object.entries(s.freshness).filter(([, info]) => info.stale);
  // filter(([, info]) => ...) : [이름, 정보] 중 정보만 꺼내서 stale 인 것만 남김
  if (staleItems.length) {
    const text = staleItems.map(([name, info]) => `${SOURCE_LABELS[name] || name}(${fmtTime(info.last_success_at)})`).join(", ");
    foot.append(el("p", "stale-note", `최신 아님: ${text}`));
  }

  box.replaceChildren(head, brief, dl, foot);
}

// -----------------------------------------------------------------------------
// 4) 바닥글 점검표
// -----------------------------------------------------------------------------
function renderHealth(h) {
  const ai = h.ai.status === "no_key" ? "AI 키 없음" : h.ai.last_call_ok === false ? "AI 최근 실패(기본 문장 사용)" : `AI ${h.ai.model}`;
  document.getElementById("health").textContent = `서버 ${h.backend} · DB ${h.db.status} · ${ai}`;
}

// -----------------------------------------------------------------------------
// 전체 새로 그리기 (처음 한 번 + 5분마다 + 새로고침 버튼)
// -----------------------------------------------------------------------------
async function refreshAll() {
  // Promise.allSettled : 여러 주문을 동시에 보내고, 일부가 실패해도 나머지 결과는 받음
  const [warnings, spots, health] = await Promise.allSettled([getWarnings(), getSpots(), getHealth()]);

  if (warnings.status === "fulfilled") renderWarnings(warnings.value);
  if (spots.status === "fulfilled") {
    renderSpots(spots.value);
  } else {
    document.getElementById("spot-list").replaceChildren(
      el("p", "error", `지점 목록을 불러오지 못했어요: ${spots.reason.message}. 서버가 켜져 있는지 확인해 주세요.`),
    );
  }
  if (health.status === "fulfilled") renderHealth(health.value);
  else document.getElementById("health").textContent = "서버에 연결할 수 없어요.";

  if (selectedSpot) openDetail(selectedSpot); // 펼쳐 둔 지점도 새 값으로
  document.getElementById("updated-at").textContent = `${fmtTime(new Date().toISOString())} 갱신`;
}

// 주소가 http://localhost:8000/#애월 처럼 #지점이름 으로 끝나면 그 지점을 처음부터 펼쳐 둠
//   location.hash : 주소의 # 부터 끝까지 ("#%EC%95%A0%EC%9B%94"),  slice(1) : 맨 앞 # 빼기
//   decodeURIComponent : 주소용 글자(%EC…)를 다시 한글로
if (location.hash.length > 1) selectedSpot = decodeURIComponent(location.hash.slice(1));

document.getElementById("refresh-btn").addEventListener("click", refreshAll);
refreshAll();                            // 처음 한 번
setInterval(refreshAll, REFRESH_MS);     // 5분마다 다시
