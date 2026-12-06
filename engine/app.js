/* HOI4 guide app engine. Knows nothing about any one country: every name, date range,
 * screen and tracker comes from DATA, which engine/build.py generates from guides/<id>/.
 *
 * DATA shape:
 * {
 *   meta:       { id, title, shortTitle, subtitle, version, patch, built, years:[first,last],
 *                 storage, legacy?:{ key, ids:{oldId:newId}, meters:{meterId:oldField} } }
 *   engine:     engine version string
 *   roles:      { steps?, focus?, decisions?, phases?, library?, setup? } -> route of that screen
 *   setup:      Block[]                          // shown in Settings
 *   sections:   [{ id, title, short, kind?, blocks: Block[] }]   kind = the screen's role
 *   phases:     [{ n, title, sub, dates, range:[start,end], blocks: Block[] }]
 *   decisions:  [{ slug, title, why }]           // why = HTML
 *   decisionsIntro: string[]                     // HTML paragraphs
 *   checklist:  [{ id, title, range:[start,end], items:[{ id, h }] }]
 *   focusPlan:  [{ n, focus, days, done, start, end }]   // from the focus screen's table
 *   timeline:   [{ when, what, r:[start,end] }]  // key dates + timing-critical (⚠️) rows
 *   meters:     [{ id, title, label, min, max, empty, zones:[{ lt?|lte?, cls, head, tip }],
 *                  notes:[{ before?|from?, text }] }]
 *   search:     [{ route, title, text }]
 *   library?:   { intro, ma, noteTitle, situations:[{ id, label, full, links:[[label,route]],
 *                 templates:[{ id, name, line, support, width, notes, core, extra?, how? }] }] }
 * }
 * Block = { t:"p", h } | { t:"h", h } | { t:"ul"|"ol", items:[html] } | { t:"check", items:[{ id, h }] }
 *       | { t:"table", head:[html], rows:[[html]] }
 * Month indexes: year*12 + month(0-11), e.g. Sep 1938 = 1938*12+8.
 * All HTML strings come from the guide and were escaped at build time.
 */
const DATA = /*__APP_DATA__*/null;

const META = DATA.meta, VERSION = META.version, PATCH = META.patch, BUILT = META.built;
const [FIRST_YEAR, LAST_YEAR] = META.years;
const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
const KEY = META.storage;
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const strip = h => String(h).replace(/<[^>]+>/g, "");

/* ---------- storage (works offline and from file://; falls back to memory) ---------- */
let storageOK = true;
/* Progress saved by an older build under another key and with other item ids is carried over once. */
function fromLegacy() {
  const L = META.legacy;
  const old = L && JSON.parse(localStorage.getItem(L.key) || "null");
  if (!old) return {};
  const id = k => L.ids[k] || k, ticks = {}, meters = {};
  Object.entries(old.ticks || {}).forEach(([k, v]) => { ticks[id(k)] = v; });
  Object.entries(L.meters || {}).forEach(([m, f]) => { if (old[f] !== undefined) meters[m] = old[f]; });
  return { ticks, meters, recent: (old.recent || []).map(r => ({ ...r, id: id(r.id) })),
    date: old.date, mode: old.mode, q: old.q };
}
const state = (() => {
  const base = { schema: 2, ticks: {}, recent: [], date: { y: FIRST_YEAR, m: 0 }, mode: "desktop", meters: {}, q: "" };
  try {
    const saved = localStorage.getItem(KEY);
    const s = saved ? JSON.parse(saved) : fromLegacy();
    const st = Object.assign(base, s);
    if (!saved && META.legacy) localStorage.setItem(KEY, JSON.stringify(st));
    return st;
  } catch (e) { storageOK = false; return base; }
})();
function save() {
  try { localStorage.setItem(KEY, JSON.stringify(state)); }
  catch (e) { storageOK = false; }
}
/* session-only memory: navigation stack, scroll positions, open Why? cards */
const sess = {
  get(k, d) { try { const v = sessionStorage.getItem(KEY + "-" + k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
  set(k, v) { try { sessionStorage.setItem(KEY + "-" + k, JSON.stringify(v)); } catch (e) {} }
};
const scrolls = sess.get("scroll", {});
const openDecs = new Set(sess.get("open", []));
const saveOpen = () => sess.set("open", [...openDecs]);
/* text of every tickable item, for the Recently done list and the toast */
const ITEMS = {};
DATA.checklist.forEach(g => g.items.forEach(i => { ITEMS[i.id] = i.h; }));
[...DATA.sections, ...DATA.phases].forEach(s => s.blocks.forEach(b => { if (b.t === "check") b.items.forEach(i => { ITEMS[i.id] = i.h; }); }));
const nowIdx = () => state.date.y * 12 + state.date.m;
const fmtIdx = i => MONTHS[i % 12] + " " + Math.floor(i / 12);

/* ---------- view mode ---------- */
function effectiveMode() { return window.innerWidth < 700 ? "mobile" : state.mode; }
function applyMode() {
  const m = effectiveMode();
  document.documentElement.dataset.mode = m;
  $("#modeBtn").textContent = m === "mobile" ? "🖥 Desktop" : "📱 Mobile";
  $("#modeBtn").disabled = window.innerWidth < 700;
  $("#modeBtn").title = window.innerWidth < 700 ? "Narrow window: mobile layout is automatic" : "Switch view mode";
}
$("#modeBtn").addEventListener("click", () => {
  state.mode = effectiveMode() === "mobile" ? "desktop" : "mobile"; save(); applyMode(); render("same");
});
window.addEventListener("resize", () => { const before = document.documentElement.dataset.mode; applyMode(); if (before !== document.documentElement.dataset.mode) render("same"); });

/* ---------- rendering helpers ---------- */
const footer = () => `<footer class="ver">${VERSION} · engine ${DATA.engine} · Patch ${PATCH} · Built ${BUILT}</footer>`;
function renderBlocks(blocks) {
  return blocks.map(b => {
    switch (b.t) {
      case "p": return `<p>${b.h}</p>`;
      case "h": return `<h3>${b.h}</h3>`;
      case "ul": return `<ul>${b.items.map(i => `<li>${i}</li>`).join("")}</ul>`;
      case "ol": return `<ol>${b.items.map(i => `<li>${i}</li>`).join("")}</ol>`;
      case "check": return `<div class="group">${b.items.map(i => checkRow(i.id, i.h)).join("")}</div>`;
      case "table": return `<div class="tw"><table><thead><tr>${b.head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${
        b.rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    }
    return "";
  }).join("");
}
function checkRow(id, html) {
  const on = !!state.ticks[id];
  return `<label class="ck${on ? " done" : ""}"><input type="checkbox" data-ck="${id}"${on ? " checked" : ""}><span class="lbl">${html}</span></label>`;
}
function section(id) { return DATA.sections.find(s => s.id === id); }
function activePhase() {
  const n = nowIdx(); let p = DATA.phases[0];
  for (const ph of DATA.phases) if (ph.range && ph.range[0] <= n) p = ph;
  return p;
}
function currentGroup() {
  const n = nowIdx();
  return DATA.checklist.find(g => g.range && g.range[0] <= n && n <= g.range[1]) || null;
}

/* ---------- Now card ---------- */
function nowCard() {
  const n = nowIdx(), ph = activePhase();
  const plan = DATA.focusPlan.filter(f => f.end >= n);
  const next = plan[0], after = plan[1];
  const actions = [];
  let overdue = 0;
  for (const g of DATA.checklist) {
    for (const it of g.items) {
      if (state.ticks[it.id]) continue;
      if (g.range && g.range[1] < n) { overdue++; continue; }
      if (actions.length < 3) actions.push(it);
    }
  }
  const warns = DATA.timeline.filter(t => t.r[1] >= n && t.r[0] <= n + 3);
  const yearOpts = []; for (let y = FIRST_YEAR; y <= LAST_YEAR; y++) yearOpts.push(`<option${y === state.date.y ? " selected" : ""}>${y}</option>`);
  const monthOpts = MONTHS.map((m, i) => `<option value="${i}"${i === state.date.m ? " selected" : ""}>${m}</option>`).join("");
  return `<div class="card now">
    <h4>Now · ${fmtIdx(n)}</h4>
    <div class="row daterow" style="margin-bottom:8px">
      <button class="stepper" data-step="-1" title="Previous month ( [ )" aria-label="Previous month">◀</button><label class="row"><span class="dlab">Date</span> <select id="dm" aria-label="Month">${monthOpts}</select><select id="dy" aria-label="Year">${yearOpts.join("")}</select></label><button class="stepper" data-step="1" title="Next month ( ] )" aria-label="Next month">▶</button>
    </div>
    <a class="phase" href="#/phases/${ph.n}">▶ ${ph.title}: ${ph.sub} <span>(${esc(ph.dates)})</span></a>
    ${next ? `<div class="kv"><span class="k">Next focus</span><span>${next.focus} <span class="sub">· ${next.days} days · done ~${esc(next.done.replace(/<[^>]+>/g,""))}</span></span></div>` : ""}
    ${after ? `<div class="kv"><span class="k">Then</span><span>${after.focus}</span></div>` : ""}
    <div class="kv"><span class="k">Next steps</span><span>${actions.length ? "" : "All steps ticked."}</span></div>
    ${actions.length ? `<div>${actions.map(a => checkRow(a.id, a.h)).join("")}</div>` : ""}
    ${overdue ? `<p class="sub"><a href="${DATA.roles.steps}">${overdue} earlier step${overdue > 1 ? "s" : ""} not ticked</a></p>` : ""}
    <div class="kv"><span class="k">Next 3 months</span><span>${warns.length ? "" : "No timing-critical items."}</span></div>
    ${warns.length ? `<ul>${warns.map(w => `<li><span class="warn">⚠️</span> <b>${w.when}</b>: ${w.what}</li>`).join("")}</ul>` : ""}
  </div>`;
}
/* Meters: a number the player reads off the game (e.g. paranoia) mapped to advice by zone. */
function meterCards() {
  const n = nowIdx();
  return DATA.meters.map(m => {
    const note = m.notes.find(x => ("before" in x && n < x.before) || ("from" in x && n >= x.from));
    const v = state.meters[m.id] ?? "";
    return `<div class="card meter"><h4>${esc(m.title)}</h4>
    <label class="row">${esc(m.label)} <input type="number" data-meter="${m.id}" id="m-${m.id}" min="${m.min}" max="${m.max}" inputmode="numeric" value="${esc(v)}" style="width:6.5em"></label>
    <div id="m-${m.id}-out">${meterZone(m, v)}</div>
    ${note ? `<p class="sub" style="margin-top:8px">${note.text}</p>` : ""}
  </div>`;
  }).join("");
}
function meterZone(m, v) {
  if (v === "" || v === null || isNaN(+v)) return `<p class="sub">${esc(m.empty)}</p>`;
  v = Math.max(m.min, Math.min(m.max, +v));
  const z = m.zones.find(z => ("lt" in z ? v < z.lt : "lte" in z ? v <= z.lte : true));
  return `<div class="zone ${z.cls}">${z.head}<small>${z.tip}</small></div>`;
}

/* ---------- search ---------- */
function searchResults(q) {
  q = (q || "").trim().toLowerCase();
  if (q.length < 2) return "";
  const terms = q.split(/\s+/);
  const hits = [];
  for (const e of DATA.search) {
    const t = e.text.toLowerCase();
    if (!terms.every(w => t.includes(w))) continue;
    let score = 0; terms.forEach(w => { score += t.split(w).length - 1; });
    const at = t.indexOf(terms[0]);
    const lineStart = Math.max(0, e.text.lastIndexOf("\n", at) + 1);
    let snip = e.text.slice(lineStart, lineStart + 170).split("\n")[0];
    if (snip.length < 20) snip = e.text.slice(Math.max(0, at - 50), at + 120);
    let h = esc(snip);
    terms.forEach(w => { h = h.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>"); });
    hits.push({ e, score, h });
  }
  hits.sort((a, b) => b.score - a.score);
  if (!hits.length) return `<p class="sub">No matches.</p>`;
  return hits.slice(0, 25).map(x => `<a href="${x.e.route}"><b>${esc(x.e.title)}</b><small>${x.h}</small></a>`).join("");
}
const searchBox = () => `<input type="search" id="q" placeholder="Search the whole guide (e.g. Kalinin, forts, Lessons of War)" value="${esc(state.q)}" aria-label="Search the guide"><div class="results" id="qres">${searchResults(state.q)}</div>`;

/* ---------- recently done ---------- */
function recentCard() {
  const r = (state.recent || []).filter(x => state.ticks[x.id] && ITEMS[x.id]);
  if (!r.length) return "";
  return `<div class="card recent" style="margin:10px 0"><h4>Recently done</h4>${r.map(x => `<div class="ri"><span>${ITEMS[x.id]}</span><button class="undo" data-undo="${x.id}">Undo</button></div>`).join("")}</div>`;
}

/* ---------- template library ---------- */
const LIB = DATA.library;
function libraryScreen(sitId) {
  const accs = LIB.situations.map(sit => {
    const open = sit.id === sitId;
    return `<div class="acc${open ? " open" : ""}" id="acc-${sit.id}">
      <a class="acc-h" href="${open ? "#/library" : "#/library/" + sit.id}" data-replace aria-expanded="${open}"><span>${esc(sit.label)}</span><span class="chev">▶</span></a>
      <div class="acc-b">${sit.templates.map(t => `<a class="tcard" href="#/library/${sit.id}/${t.id}"><span class="n">${esc(t.name)}</span> <span class="w">· width ${t.width}</span><span class="j">${t.line}</span><span class="j">${t.notes}</span></a>`).join("")}</div>
    </div>`;
  }).join("");
  const sitObj = LIB.situations.find(x => x.id === sitId);
  const crumbs = [["Template Library", "#/library"]].concat(sitObj ? [[sitObj.label, "#/library/" + sitObj.id]] : []);
  return { crumbs, scrollTo: sitId ? "acc-" + sitId : null, keepScroll: true,
    html: `<h2 tabindex="-1">Template Library</h2><p class="sub">Tap a situation, then a template.</p>${accs}<p class="sub" style="margin-top:12px">${LIB.ma}</p>` };
}
function templateScreen(sitId, tplId) {
  const sit = LIB.situations.find(x => x.id === sitId);
  const t = sit && sit.templates.find(x => x.id === tplId);
  if (!t) return notFound();
  const rows = [["Situation", sit.full], ["Line battalions", t.line], ["Support companies", t.support], ["Width", t.width], ["Notes", t.notes]]
    .concat(t.extra || []).filter(r => r[1]);
  const links = (sit.links || []).map(l => `<a class="dl" href="${l[1]}">${esc(l[0])}</a>`).join(" · ");
  return { crumbs: [["Template Library", "#/library"], [sit.label, "#/library/" + sit.id], [t.name, "#/library/" + sit.id + "/" + t.id]],
    html: `<h2 tabindex="-1">${esc(t.name)}</h2><p class="sub">${esc(sit.label)}</p>
      <div class="spec">${rows.map(r => `<span class="k">${r[0]}</span><span>${r[1]}</span>`).join("")}</div>
      ${t.how ? `<h3>How to use it</h3><ol>${t.how.map(h => `<li>${h}</li>`).join("")}</ol>` : ""}
      ${t.core ? `<p>${t.core}</p>` : ""}
      ${LIB.ma ? `<h3>${esc(LIB.noteTitle)}</h3><p>${LIB.ma}</p>` : ""}
      ${links ? `<h3>Related</h3><p class="links">${links}</p>` : ""}
      <div class="btnrow"><button class="bigbtn primary" data-back>◀ Back to ${esc(sit.label)}</button></div>` };
}

/* ---------- screens ---------- */
function homeScreen() {
  const ph = activePhase();
  const btns = DATA.sections.map(s => {
    const active = s.kind === "phases";
    const route = s.kind === "decisions" ? "#/decisions" : s.kind === "phases" ? "#/phases" : s.kind === "library" ? "#/library" : "#/s/" + s.id;
    return `<a class="navbtn${active ? " active" : ""}" href="${route}"><span class="t">${esc(s.title)}</span><span class="s">${active ? "Now: " + ph.title + " · " + esc(ph.dates) : esc(s.short)}</span></a>`;
  }).join("");
  return { crumbs: [], html: `<h2 tabindex="-1">${esc(META.title)}</h2>
    <p class="sub">${esc(META.subtitle)}</p>
    <div class="hometop">${nowCard()}<div>${meterCards()}<div class="card" style="margin-top:12px"><h4>Search</h4>${searchBox()}</div></div></div>
    <div class="grid">${btns}</div>` };
}
function nowScreen() {
  return { crumbs: [["Now", "#/now"]], html: `<h2 tabindex="-1">Now</h2><p class="sub">Set the in-game date; the card follows the plan.</p>${nowCard()}${recentCard()}${meterCards()}` };
}
function searchScreen() {
  return { crumbs: [["Search", "#/search"]], html: `<h2 tabindex="-1">Search</h2><div class="card">${searchBox()}</div>` };
}
function sectionScreen(id) {
  const s = section(id);
  if (!s) return notFound();
  if (s.kind === "steps") return stepsScreen(s);
  if (s.kind === "library") return libraryScreen();
  return { crumbs: [[s.title, "#/s/" + id]], html: `<h2 tabindex="-1">${esc(s.title)}</h2><p class="sub">${esc(s.short)}</p>${renderBlocks(s.blocks)}` };
}
function stepsScreen(s) {
  const cur = currentGroup();
  const total = DATA.checklist.reduce((a, g) => a + g.items.length, 0);
  const done = DATA.checklist.reduce((a, g) => a + g.items.filter(i => state.ticks[i.id]).length, 0);
  const groups = DATA.checklist.map(g => {
    const d = g.items.filter(i => state.ticks[i.id]).length;
    return `<div class="group${cur && cur.id === g.id ? " cur" : ""}" id="${g.id}"><h3><span>${g.title}${cur && cur.id === g.id ? ' <span class="warn">· now</span>' : ""}</span><span class="prog">${d}/${g.items.length}</span></h3>${g.items.map(i => checkRow(i.id, i.h)).join("")}</div>`;
  }).join("");
  return { crumbs: [[s.title, "#/s/" + s.id]], scrollTo: cur ? cur.id : null,
    keepScroll: true,
    html: `<h2 tabindex="-1">${esc(s.title)}</h2><p class="sub">${done} of ${total} steps done · progress is saved on this device · ticked steps stay here and can be unticked</p>${recentCard()}${renderBlocks(s.blocks)}${groups}` };
}
function phasesMenu() {
  const ph = activePhase();
  return { crumbs: [["Phases", "#/phases"]], html: `<h2 tabindex="-1">Phases 1–6</h2><p class="sub">The highlighted phase matches your in-game date (${fmtIdx(nowIdx())}).</p>
    <div class="grid">${DATA.phases.map(p => `<a class="navbtn${p.n === ph.n ? " active" : " alt"}" href="#/phases/${p.n}"><span class="t">${p.title} · ${esc(p.dates)}</span><span class="s">${p.sub}</span></a>`).join("")}</div>` };
}
function phaseScreen(n) {
  const p = DATA.phases.find(x => x.n === n);
  if (!p) return notFound();
  const prev = DATA.phases.find(x => x.n === n - 1), next = DATA.phases.find(x => x.n === n + 1);
  return { crumbs: [["Phases", "#/phases"], [p.title, "#/phases/" + n]],
    html: `<h2 tabindex="-1">${p.title}: ${p.sub}</h2><p class="sub">${esc(p.dates)}</p>${renderBlocks(p.blocks)}
    <div class="pager">${prev ? `<a class="navbtn alt" href="#/phases/${prev.n}"><span class="t">◀ ${prev.title}</span><span class="s">${esc(prev.dates)}</span></a>` : "<span></span>"}
    ${next ? `<a class="navbtn alt" href="#/phases/${next.n}" style="text-align:right"><span class="t">${next.title} ▶</span><span class="s">${esc(next.dates)}</span></a>` : "<span></span>"}</div>` };
}
function decisionsScreen(slug) {
  const d = slug ? DATA.decisions.find(x => x.slug === slug) : null;
  if (d) { openDecs.add(d.slug); saveOpen(); }
  const cards = DATA.decisions.map(x => { const o = openDecs.has(x.slug); return `<div class="dec${o ? " open" : ""}${d && d.slug === x.slug ? " target" : ""}" id="d-${x.slug}">
      <div class="dt"><span>${x.title}</span><button class="why" data-why="${x.slug}" aria-expanded="${o}">Why?</button></div>
      <div class="body">${x.why}</div></div>`; }).join("");
  const crumbs = [["Key Decisions", "#/decisions"]];
  if (d) crumbs.push([strip(d.title), "#/decisions/" + d.slug]);
  return { crumbs, scrollTo: d ? "d-" + d.slug : null, keepScroll: true,
    html: `<h2 tabindex="-1">Key Decisions</h2>${DATA.decisionsIntro.map(p => `<p class="sub">${p}</p>`).join("")}
      <div class="btnrow"><button class="bigbtn" id="openAll">Open all</button><button class="bigbtn" id="closeAll">Close all</button></div>${cards}` };
}
function settingsScreen() {
  const m = state.mode;
  return { crumbs: [["Settings", "#/settings"]], html: `<h2 tabindex="-1">Settings</h2>
    <div class="card"><h4>Version</h4><p><b>${VERSION}</b> · Patch ${PATCH} · Built ${BUILT}</p>
      <p class="sub">Works offline from a single file. ${storageOK ? "Progress is saved in this browser." : "This browser blocks local storage, so progress lasts only until you close the page."}</p></div>
    <div class="card" style="margin-top:12px"><h4>View mode</h4>
      <div class="btnrow"><button class="bigbtn${m === "desktop" ? " on" : ""}" data-mode="desktop">🖥 Desktop half-screen</button><button class="bigbtn${m === "mobile" ? " on" : ""}" data-mode="mobile">📱 Mobile</button></div>
      <p class="sub">Desktop is sized for half of a 27" portrait monitor (about 1440 × 1280). Windows narrower than 700 px always use mobile.</p></div>
    <div class="card" style="margin-top:12px"><h4>Progress</h4>
      <p>${Object.values(state.ticks).filter(Boolean).length} items ticked · in-game date ${fmtIdx(nowIdx())}</p>
      <div class="btnrow" id="resetRow"><button class="bigbtn danger" id="reset1">Reset progress…</button></div></div>
    <div class="card" style="margin-top:12px"><h4>Keyboard shortcuts</h4>
      <p><kbd>/</kbd> search · <kbd>h</kbd> home · <kbd>n</kbd> now · <kbd>s</kbd> step-by-step · <kbd>f</kbd> focus order · <kbd>[</kbd> <kbd>]</kbd> previous / next month · <kbd>Esc</kbd> back</p></div>
    <h3>Setup and patch notes</h3>${renderBlocks(DATA.setup)}` };
}
function notFound() {
  return { crumbs: [["Not found", location.hash]], html: `<h2 tabindex="-1">Screen not found</h2><p>That link doesn't match a screen. <a href="#/">Go home</a>.</p>` };
}

/* ---------- router ---------- */
function route() {
  const h = location.hash || "#/";
  const p = h.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (!p.length) return homeScreen();
  if (p[0] === "s" && p[1]) {
    const s = section(p[1]);
    if (s && s.kind === "decisions") return decisionsScreen();
    if (s && s.kind === "phases") return phasesMenu();
    if (s && s.kind === "library") return libraryScreen();
    return sectionScreen(p[1]);
  }
  if (p[0] === "library") return p[2] ? templateScreen(p[1], p[2]) : libraryScreen(p[1]);
  if (p[0] === "phases") return p[1] ? phaseScreen(+p[1]) : phasesMenu();
  if (p[0] === "decisions") return decisionsScreen(p[1]);
  if (p[0] === "now") return nowScreen();
  if (p[0] === "search") return searchScreen();
  if (p[0] === "settings") return settingsScreen();
  return notFound();
}
function parentOf(crumbs) { return crumbs.length > 1 ? crumbs[crumbs.length - 2][1] : "#/"; }

/* Navigation stack: kept in sessionStorage so Back still works after a reload.
 * Back = previous screen in this tab; with no history inside the app, go up one breadcrumb level. */
let navStack = sess.get("nav", []);
const curHash = () => location.hash || "#/";
let shownHash = null, current = null;
function saveScroll() { if (shownHash !== null) { scrolls[shownHash] = $("#main").scrollTop; sess.set("scroll", scrolls); } }

function render(mode) {
  // mode: "fwd" (new screen, scroll top), "back" (restore scroll), "same" (re-render in place)
  const main = $("#main");
  const keep = mode === "same" ? main.scrollTop : null;
  current = route();
  const crumbs = [["Home", "#/"]].concat(current.crumbs);
  $("#crumbs").innerHTML = crumbs.map((c, i) => i === crumbs.length - 1 ? `<span>${esc(c[0])}</span>` : `<a href="${c[1]}">${esc(c[0])}</a>`).join('<span class="sep">›</span>');
  const anim = mode === "fwd" ? "" : mode === "back" ? " back" : "";
  main.innerHTML = `<div class="screen${anim}"${mode === "same" ? ' style="animation:none"' : ""}>${current.html}${footer()}</div>`;
  if (mode === "same") main.scrollTop = keep;
  else if (mode === "back" && scrolls[curHash()] !== undefined) main.scrollTop = scrolls[curHash()];
  else if (current.scrollTo) { const el = document.getElementById(current.scrollTo); if (el) el.scrollIntoView({ block: "start" }); else main.scrollTop = 0; }
  else main.scrollTop = 0;
  if (mode !== "same") { const h2 = $("h2", main); if (h2) h2.focus({ preventScroll: true }); }
  if (location.hash === "#/search") { const q = $("#q"); if (q) q.focus(); }
  shownHash = curHash();
  document.title = (current.crumbs.length ? current.crumbs[current.crumbs.length - 1][0] + " · " : "") + META.shortTitle + " " + VERSION;
}
function onHash() {
  const h = curHash();
  saveScroll();
  let dir = "fwd";
  if (navStack.length > 1 && navStack[navStack.length - 2] === h) { navStack.pop(); dir = "back"; }
  else if (navStack[navStack.length - 1] !== h) navStack.push(h);
  if (navStack.length > 60) navStack = navStack.slice(-60);
  sess.set("nav", navStack);
  render(dir);
}
function goBack() {
  if (navStack.length > 1) { history.back(); return; }
  const parent = parentOf([["Home", "#/"]].concat(current ? current.crumbs : []));
  if (parent === curHash()) return;
  saveScroll();
  navStack = [parent]; sess.set("nav", navStack);
  history.replaceState(null, "", parent);
  render("back");
}
/* Accordion toggles change the URL without adding history, so Back skips them. */
function replaceRoute(h) {
  saveScroll();
  history.replaceState(null, "", h);
  navStack[navStack.length - 1] = h; sess.set("nav", navStack);
  const keep = $("#main").scrollTop;
  render("same"); $("#main").scrollTop = keep;
  const el = document.getElementById("acc-" + h.split("/")[2]);
  if (el) { const r = el.getBoundingClientRect(); if (r.top < 60 || r.top > window.innerHeight - 120) el.scrollIntoView({ block: "start" }); }
}
window.addEventListener("hashchange", onHash);
window.addEventListener("beforeunload", saveScroll);
$("#backBtn").addEventListener("click", goBack);
$("#bBack").addEventListener("click", goBack);
document.querySelectorAll("#bottom [data-go]").forEach(b => b.addEventListener("click", () => { location.hash = b.dataset.go; }));

/* ---------- ticks, toast and undo ---------- */
let toastTimer = null;
function setTick(id, on) {
  state.ticks[id] = on;
  state.recent = (state.recent || []).filter(x => x.id !== id);
  if (on) state.recent.unshift({ id, t: Date.now() });
  state.recent = state.recent.slice(0, 10);
  save();
}
function showToast(id) {
  const tmp = document.createElement("div"); tmp.innerHTML = ITEMS[id] || "";
  const txt = tmp.textContent.trim();
  $("#toastMsg").textContent = "Done: " + (txt.length > 60 ? txt.slice(0, 57) + "…" : txt);
  $("#toastUndo").dataset.undo = id;
  $("#toast").classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("#toast").classList.remove("show"), 6000);
}
function undo(id) {
  setTick(id, false);
  $("#toast").classList.remove("show");
  render("same");
}

/* ---------- interactions (event delegation) ---------- */
document.addEventListener("change", e => {
  const t = e.target;
  if (t.dataset && t.dataset.ck) {
    setTick(t.dataset.ck, t.checked);
    if (t.checked) showToast(t.dataset.ck);
    const h = curHash();
    if (h === "#/" || h === "#/now") setTimeout(() => render("same"), 350);   // ticked step leaves the Now card
    else render("same");
  }
  if (t.id === "dm" || t.id === "dy") {
    state.date = { y: +$("#dy").value, m: +$("#dm").value }; save(); render("same");
  }
});
document.addEventListener("input", e => {
  const t = e.target;
  if (t.dataset && t.dataset.meter) {
    const m = DATA.meters.find(x => x.id === t.dataset.meter);
    state.meters[m.id] = t.value; save(); $(`#m-${m.id}-out`).innerHTML = meterZone(m, t.value);
  }
  if (t.id === "q") { state.q = t.value; save(); $("#qres").innerHTML = searchResults(t.value); }
});
function stepMonth(d) {
  let i = nowIdx() + d;
  i = Math.max(FIRST_YEAR * 12, Math.min(LAST_YEAR * 12 + 11, i));
  state.date = { y: Math.floor(i / 12), m: i % 12 }; save(); render("same");
}
document.addEventListener("click", e => {
  const rep = e.target.closest("a[data-replace]");
  if (rep) { e.preventDefault(); replaceRoute(rep.getAttribute("href")); return; }
  const why = e.target.closest("[data-why]");
  if (why) {
    const card = why.closest(".dec"); const open = card.classList.toggle("open");
    why.setAttribute("aria-expanded", open);
    if (open) openDecs.add(why.dataset.why); else openDecs.delete(why.dataset.why);
    saveOpen(); return;
  }
  if (e.target.id === "openAll" || e.target.id === "closeAll") {
    const open = e.target.id === "openAll";
    document.querySelectorAll(".dec").forEach(c => { c.classList.toggle("open", open); $(".why", c).setAttribute("aria-expanded", open); });
    DATA.decisions.forEach(d => open ? openDecs.add(d.slug) : openDecs.delete(d.slug)); saveOpen();
    return;
  }
  const un = e.target.closest("[data-undo]");
  if (un) { undo(un.dataset.undo); return; }
  const st = e.target.closest("[data-step]");
  if (st) { stepMonth(+st.dataset.step); return; }
  if (e.target.closest("[data-back]")) { goBack(); return; }
  const mb = e.target.closest("[data-mode]");
  if (mb && mb.tagName === "BUTTON") { state.mode = mb.dataset.mode; save(); applyMode(); render("same"); return; }
  if (e.target.id === "reset1") {
    $("#resetRow").innerHTML = `<button class="bigbtn danger" id="reset2">Yes, clear all ticks</button><button class="bigbtn" id="resetNo">Cancel</button>`;
    return;
  }
  if (e.target.id === "reset2") { state.ticks = {}; state.recent = []; state.meters = {}; save(); render("same"); return; }
  if (e.target.id === "resetNo") { render("same"); return; }
});
document.addEventListener("keydown", e => {
  const tag = (document.activeElement && document.activeElement.tagName) || "";
  if (/INPUT|SELECT|TEXTAREA/.test(tag) || e.ctrlKey || e.metaKey || e.altKey) return;
  const go = h => { e.preventDefault(); location.hash = h; };
  switch (e.key) {
    case "Escape": e.preventDefault(); goBack(); break;
    case "/": if (curHash() === "#/") { e.preventDefault(); $("#q").focus(); } else go("#/search"); break;
    case "h": go("#/"); break;
    case "n": go("#/now"); break;
    case "s": if (DATA.roles.steps) go(DATA.roles.steps); break;
    case "f": if (DATA.roles.focus) go(DATA.roles.focus); break;
    case "[": stepMonth(-1); break;
    case "]": stepMonth(1); break;
  }
});

/* ---------- start ---------- */
applyMode();
if (navStack[navStack.length - 1] !== curHash()) navStack.push(curHash());
sess.set("nav", navStack);
render(scrolls[curHash()] !== undefined ? "back" : "fwd");
