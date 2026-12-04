"use strict";
// "Lakeserve over time": every nightly run of Lakeserve's main (nightly/ in this repository), from the index.json the
// Nightly workflow publishes, by commit, with the releases marked. Uses el, svg, hover, showTip and fmtS of app.js.

const NSTATE = { topo: "single", suite: "tpcds", sf: "100", phase: "warm", metric: "sum", run: null, query: null, all: false };
const NTOPO = { single: "Single node", multi: "Multi-node" };
const NSUITES = { tpch: "TPC-H", tpcds: "TPC-DS", clickbench: "ClickBench" };
let NIGHTLY = null, NBASE = "";
const nDetails = new Map();

const nKey = () => `${NSTATE.topo}/${NSTATE.suite}/${NSTATE.suite === "clickbench" ? "1" : NSTATE.sf}`;
const short = (sha) => (sha || "").slice(0, 9);
const day = (iso) => (iso || "").slice(0, 10);
const commitUrl = (sha) => `${NIGHTLY.lakeserve_repo}/commit/${sha}`;
const releaseUrl = (tag) => `${NIGHTLY.lakeserve_repo}/releases/tag/${tag}`;
const when = (r) => new Date(r.commit_date || r.date).getTime();
const value = (cell) => cell && cell[NSTATE.phase] && cell[NSTATE.phase].n ? cell[NSTATE.phase][NSTATE.metric] : null;
function pct(a, b) {
  if (a == null || b == null || !b) return "–";
  const d = (a / b - 1) * 100;
  return (d > 0 ? "+" : "") + d.toFixed(Math.abs(d) < 10 ? 1 : 0) + "%";
}
// Runs that measured the current cell, oldest commit first.
function series(key) {
  return NIGHTLY.runs.filter((r) => value(r.cells[key]) != null).map((r) => ({ run: r, v: value(r.cells[key]), cell: r.cells[key] }));
}
async function detail(run) {
  if (!nDetails.has(run)) nDetails.set(run, fetch(`${NBASE}runs/${run}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null));
  return nDetails.get(run);
}

function nSeg(title, options, selected, pick, cell = false) {
  return el("div", { class: "fgroup" }, el("span", { class: "flabel", text: title }),
    el("div", { class: "seg", role: "radiogroup", "aria-label": title }, Object.entries(options).map(([k, v]) =>
      el("button", { type: "button", role: "radio", "aria-checked": String(k === selected), onclick: () => {
        pick(k); NSTATE.run = null;
        if (cell) NSTATE.query = null;  // another cell has other statements
        nRender();
      } }, v))));
}

// A line over time: points {t, v, lo, hi, err, sel, title, rows, click}, sorted by t. lo and hi draw a whisker (the
// fastest and slowest warm run); a point with err is drawn as a failure at the top. Releases are dashed lines.
function lineChart(points, label) {
  const W = 1140, H = 300, left = 58, right = 18, top = 28, bottom = 34;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": label });
  const xs = points.map((p) => p.t);
  const releases = (NIGHTLY.releases || []).filter((r) => r.commit_date || r.date);
  let x0 = Math.min(...xs), x1 = Math.max(...xs);
  // Releases up to a month before the first run are drawn, so the chart starts at the release the runs follow.
  const relTimes = releases.map((r) => new Date(r.commit_date || r.date).getTime()).filter((t) => t >= x0 - 31 * 864e5 && t <= x1 + 864e5);
  x0 = Math.min(x0, ...relTimes); x1 = Math.max(x1, ...relTimes);
  if (x1 - x0 < 864e5) { x0 -= 864e5 / 2; x1 += 864e5 / 2; }
  const pad = (x1 - x0) * 0.04;
  const x = (t) => left + ((t - (x0 - pad)) / (x1 - x0 + 2 * pad)) * (W - left - right);
  const vals = points.filter((p) => !p.err).flatMap((p) => [p.v, p.hi].filter((v) => v != null));
  const ymax = (vals.length ? Math.max(...vals) : 1) * 1.18;
  const step = niceStep(ymax / 5);
  const ytop = Math.ceil(ymax / step) * step;
  const y = (v) => top + (1 - v / ytop) * (H - top - bottom);
  for (let v = 0; v <= ymax + 1e-9; v += step) {
    root.append(svg("line", { class: v ? "grid" : "axis", x1: left, x2: W - right, y1: y(v), y2: y(v) }));
    root.append(svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end", text: v ? fmtS(v) : "0" }));
  }
  // Dates along the bottom: as many as fit.
  const days = Math.max(1, Math.round((x1 - x0) / 864e5));
  const every = Math.max(1, Math.ceil(days / 10));
  for (let t = Math.ceil(x0 / 864e5) * 864e5, i = 0; t <= x1; t += 864e5, i++) {
    if (i % every) continue;
    root.append(svg("text", { x: x(t), y: H - 12, "text-anchor": "middle", text: new Date(t).toISOString().slice(5, 10) }));
  }
  // The releases: a dashed line at the release's commit, its tag on top.
  for (const r of releases) {
    const t = new Date(r.commit_date || r.date).getTime();
    if (t < x0 || t > x1) continue;
    const g = svg("g", { class: "release" });
    g.append(svg("line", { x1: x(t), x2: x(t), y1: top - 10, y2: H - bottom }));
    g.append(svg("text", { x: x(t) + 4, y: top - 14, text: r.tag }));
    const hit = svg("rect", { class: "hit", x: x(t) - 5, y: top - 24, width: 10 + r.tag.length * 7, height: H - bottom - top + 24 });
    g.append(hit);
    hover(hit, (e) => showTip(e, r.tag, [{ label: "released", value: day(r.date) }, { label: "commit", value: short(r.sha) }]));
    hit.addEventListener("click", () => window.open(releaseUrl(r.tag), "_blank", "noopener"));
    root.append(g);
  }
  const ok = points.filter((p) => !p.err);
  root.append(svg("path", { class: "trend", d: ok.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("") }));
  for (const p of points) {
    const cx = x(p.t), cy = p.err ? top + 4 : y(p.v);
    if (!p.err && p.lo != null && p.hi != null && p.hi > p.lo) {
      root.append(svg("line", { class: "whisker", x1: cx, x2: cx, y1: y(p.lo), y2: y(p.hi) }));
      for (const v of [p.lo, p.hi]) root.append(svg("line", { class: "whisker", x1: cx - 3, x2: cx + 3, y1: y(v), y2: y(v) }));
    }
    const dot = p.err ? svg("path", { class: "pt err", d: `M${cx - 4},${cy - 4}L${cx + 4},${cy + 4}M${cx + 4},${cy - 4}L${cx - 4},${cy + 4}` })
                      : svg("circle", { class: "pt" + (p.sel ? " sel" : "") + (p.warn ? " err" : ""), cx, cy, r: p.sel ? 5.5 : 4 });
    const hit = svg("circle", { class: "hit", cx, cy, r: 11 });
    root.append(dot, hit);
    hover(hit, (e) => showTip(e, p.title, p.rows));
    if (p.click) hit.addEventListener("click", p.click);
  }
  return root;
}

function nChart(points) {
  return lineChart(points.map((p, i) => {
    const prev = points[i - 1], errs = p.cell.errors || 0;
    return {
      t: when(p.run), v: p.v, sel: p.run.run === NSTATE.run, warn: errs > 0,
      title: `${short(p.run.sha)} · ${day(p.run.commit_date || p.run.date)}`,
      rows: [
        { label: p.run.subject ? p.run.subject.slice(0, 60) : "", value: "" },
        { label: NSTATE.metric === "sum" ? "total" : "geometric mean", value: fmtS(p.v), color: "var(--c-lakeserve)" },
        { label: "vs the run before", value: prev ? pct(p.v, prev.v) : "–" },
        { label: "statements", value: `${p.cell[NSTATE.phase].n}${errs ? ` · ${errs} failed` : ""}` },
        { label: "measured", value: `${day(p.run.date)} · ${p.run.plan}` }],
      click: () => { NSTATE.run = p.run.run; nRender(); },
    };
  }), `Lakeserve ${NSUITES[NSTATE.suite]} over time`);
}

// One statement of the current cell over every run, from history/TOPOLOGY/SUITE/SF.json.
const nHistories = new Map();
function historyOf(key) {
  if (!nHistories.has(key)) nHistories.set(key, fetch(`${NBASE}history/${key}.json`, { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : null)).catch(() => null));
  return nHistories.get(key);
}
async function nQuery(host) {
  const q = NSTATE.query;
  if (!q) { host.hidden = true; host.replaceChildren(); return; }
  host.hidden = false;
  const key = nKey(), h = await historyOf(key);
  if (!h) { host.replaceChildren(el("p", { class: "card-note", text: "This cell's statement history isn't published yet." })); return; }
  const qs = [...new Set(h.runs.flatMap((r) => Object.keys(r.q)))].sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)) || a.localeCompare(b));
  const warm = NSTATE.phase === "warm";
  const pts = h.runs.filter((r) => r.q[q] != null).map((r) => {
    const e = r.q[q];
    const err = !Array.isArray(e);
    return { run: r, err, v: err ? null : e[warm ? 1 : 0], lo: !err && warm ? e[2] : null, hi: !err && warm ? e[3] : null, msg: err ? e.error : "" };
  }).filter((p) => p.err || p.v != null);
  const subjects = Object.fromEntries(NIGHTLY.runs.map((r) => [r.run, r.subject]));
  const sel = el("select", { onchange: (e) => { NSTATE.query = e.target.value; nQuery(host); } },
    qs.map((x) => el("option", { value: x, text: x, selected: x === q })));
  const close = el("button", { type: "button", class: "ghost more", onclick: () => { NSTATE.query = null; nQuery(host); }, text: "Close ✕" });
  const name = NSTATE.suite === "clickbench" ? "ClickBench" : `${NSUITES[NSTATE.suite]} SF=${NSTATE.sf}`;
  const ok = pts.filter((p) => !p.err), last = ok[ok.length - 1];
  const chart = pts.length ? lineChart(pts.map((p, i) => {
    const prev = ok[ok.indexOf(p) - 1];
    return {
      t: when(p.run), v: p.v, lo: p.lo, hi: p.hi, err: p.err, sel: p.run.run === NSTATE.run,
      title: `${q} · ${short(p.run.sha)} · ${day(p.run.commit_date || p.run.date)}`,
      rows: p.err ? [{ label: "failed", value: "" }, { label: p.msg.slice(0, 80), value: "" }] : [
        { label: subjects[p.run.run] ? subjects[p.run.run].slice(0, 60) : "", value: "" },
        { label: warm ? "warm, median" : "cold", value: fmtS(p.v), color: "var(--c-lakeserve)" },
        ...(warm && p.lo != null ? [{ label: "warm runs, fastest to slowest", value: `${fmtS(p.lo)} – ${fmtS(p.hi)}` }] : []),
        { label: "vs the run before", value: prev ? pct(p.v, prev.v) : "–" }],
      click: () => { NSTATE.run = p.run.run; nRender(); },
    };
  }), `${q} over time`) : el("p", { class: "card-note", text: `No run has ${q} in this cell.` });
  host.replaceChildren(
    el("div", { class: "card-head" }, el("h2", { class: "mono", text: `${q} over time` }),
      el("span", { class: "tag", text: `${name} · ${NTOPO[NSTATE.topo]}` }),
      el("span", { class: "headline" }, last ? el("span", {}, "Latest ", el("b", { text: fmtS(last.v) }), ` at ${short(last.run.sha)}`) : null)),
    el("div", { class: "controls nq-controls" }, "Statement", sel, close),
    el("div", { class: "nchart" }, chart),
    el("div", { class: "card-foot" }, el("span", { text: warm
      ? "Warm · the median of the warm runs, with the fastest and slowest of them · each point is one night's build of main · click a point for that run's statements"
      : "Cold · the first run after every server restarted with its caches emptied · each point is one night's build of main" })));
}

function niceStep(raw) {
  const p = 10 ** Math.floor(Math.log10(raw || 1));
  return [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw) || 10 * p;
}

function spark(points) {
  const W = 120, H = 22;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, class: "spark", "aria-hidden": "true" });
  if (points.length < 2) return root;
  const vs = points.map((p) => p.v), lo = Math.min(...vs), hi = Math.max(...vs);
  const x = (i) => (i / (points.length - 1)) * (W - 4) + 2;
  const y = (v) => hi === lo ? H / 2 : H - 3 - ((v - lo) / (hi - lo)) * (H - 6);
  root.append(svg("path", { class: "trend", d: points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.v).toFixed(1)}`).join("") }));
  return root;
}

// Every suite and scale of the current topology and protocol: the latest run, the one before, the trend.
function nTable() {
  const rows = [];
  for (const suite of Object.keys(NSUITES)) {
    for (const sf of suite === "clickbench" ? ["1"] : ["1", "10", "100", "1000"]) {
      const key = `${NSTATE.topo}/${suite}/${sf}`;
      const pts = series(key);
      if (!pts.length) continue;
      const last = pts[pts.length - 1], prev = pts[pts.length - 2];
      const sel = suite === NSTATE.suite && (suite === "clickbench" || sf === NSTATE.sf);
      const delta = prev ? last.v / prev.v - 1 : null;
      rows.push(el("tr", { class: (sel ? "sel " : "") + "row", onclick: () => { NSTATE.suite = suite; NSTATE.sf = sf; NSTATE.run = null; NSTATE.query = null; nRender(); } },
        el("td", { class: "nm", text: suite === "clickbench" ? "ClickBench" : `${NSUITES[suite]} SF=${sf}` }),
        el("td", { class: "v", text: fmtS(last.v) }),
        el("td", { class: "d " + (delta == null ? "" : delta > 0.03 ? "worse" : delta < -0.03 ? "better" : ""), text: prev ? pct(last.v, prev.v) : "–" }),
        el("td", { class: "sp" }, spark(pts.slice(-30))),
        el("td", { class: "c" }, el("a", { href: commitUrl(last.run.sha), target: "_blank", rel: "noopener", text: short(last.run.sha), onclick: (e) => e.stopPropagation() })),
        el("td", { class: "c", text: day(last.run.date) }),
        el("td", { class: "c" + (last.cell.errors ? " worse" : ""), text: last.cell.errors ? `${last.cell.errors} failed` : "" })));
    }
  }
  return el("table", { class: "lb nt" },
    el("thead", {}, el("tr", {}, ["", NSTATE.metric === "sum" ? "Total" : "Geo. mean", "vs before", "Last 30 runs", "Commit", "Measured", ""].map((h) => el("th", { text: h })))),
    el("tbody", {}, rows));
}

// The statements of one run against the run before it, largest changes first.
async function nDetail(host, runId) {
  const pts = series(nKey());
  const i = pts.findIndex((p) => p.run.run === runId);
  if (i < 0) { host.replaceChildren(); return; }
  const cur = await detail(runId), prev = i > 0 ? await detail(pts[i - 1].run.run) : null;
  const c = cur && cur.cells[nKey()], p = prev && prev.cells[nKey()];
  if (!c) { host.replaceChildren(el("p", { class: "card-note", text: "Per-statement results of this run aren't available." })); return; }
  const rows = Object.entries(c.statements).map(([q, s]) => {
    const a = s[NSTATE.phase], b = p && p.statements[q] && p.statements[q][NSTATE.phase];
    const changed = p && p.statements[q] && s.digests && p.statements[q].digests && s.digests.join() !== p.statements[q].digests.join();
    return { q, a, b, r: a != null && b != null ? a / b : null, err: s.error, changed };
  }).sort((x, y) => (y.err ? 1e9 : y.r == null ? 0 : Math.abs(Math.log(y.r)) * Math.max(y.a, y.b))
                  - (x.err ? 1e9 : x.r == null ? 0 : Math.abs(Math.log(x.r)) * Math.max(x.a, x.b)));
  const run = pts[i].run;
  const h = await historyOf(nKey());
  const trend = (q) => {
    if (!h) return [];
    const k = NSTATE.phase === "warm" ? 1 : 0;
    return h.runs.filter((r) => Array.isArray(r.q[q]) && r.q[q][k] != null).slice(-30).map((r) => ({ v: r.q[q][k] }));
  };
  const open = (q) => {
    NSTATE.query = q;
    const card = document.getElementById("nightly-query");
    nQuery(card).then(() => card.scrollIntoView({ behavior: "smooth", block: "start" }));
  };
  const shown = NSTATE.all ? rows : rows.slice(0, 25);
  const toggle = rows.length > 25 ? el("button", { type: "button", class: "ghost more", onclick: () => { NSTATE.all = !NSTATE.all; nDetail(host, runId); },
    text: NSTATE.all ? "Show the 25 that changed most ▴" : `Show all ${rows.length} statements ▾` }) : null;
  host.replaceChildren(
    el("div", { class: "card-head nd-head" }, el("h2", { text: `${short(run.sha)}` }),
      el("span", { class: "tag" }, el("a", { href: commitUrl(run.sha), target: "_blank", rel: "noopener", text: run.subject || "commit ↗" })),
      el("span", { class: "headline", text: prev ? `against ${short(pts[i - 1].run.sha)}, the run before` : "the first run of this cell" })),
    el("div", { class: "nd-body" }, el("table", { class: "lb nd" },
      el("thead", {}, el("tr", {}, ["Statement", "This run", "Run before", "Change", "Over time", ""].map((x) => el("th", { text: x })))),
      el("tbody", {}, shown.map((r) => el("tr", { class: "row" + (r.q === NSTATE.query ? " sel" : ""), title: `${r.q} over time`, onclick: () => open(r.q) },
        el("td", { class: "nm", text: r.q }),
        el("td", { class: "v", text: r.err ? "failed" : fmtS(r.a) }),
        el("td", { class: "v", text: fmtS(r.b) }),
        el("td", { class: "d " + (r.r == null ? "" : r.r > 1.1 ? "worse" : r.r < 0.9 ? "better" : ""), text: r.r == null ? "–" : pct(r.a, r.b) }),
        el("td", { class: "sp" }, spark(trend(r.q))),
        el("td", { class: "c", title: r.err || "", text: r.err ? r.err.slice(0, 80) : r.changed ? "answer changed" : "" })))))),
    el("div", { class: "card-foot" }, el("span", { text: `${rows.length} statements, ${NSTATE.all ? "all" : "the 25 that changed most"} shown, by how much they changed (${NSTATE.phase === "warm" ? "the median of the warm runs" : "the cold run"}) · click one for its history · raw results: runs/${runId}.json` }), toggle));
}

function nRender() {
  const sec = document.getElementById("nightly");
  if (!sec || !NIGHTLY) return;
  const sfs = NSTATE.suite === "clickbench" ? null : Object.fromEntries(["1", "10", "100", "1000"]
    .filter((sf) => NIGHTLY.runs.some((r) => r.cells[`${NSTATE.topo}/${NSTATE.suite}/${sf}`])).map((sf) => [sf, `SF=${sf}`]));
  if (sfs && !(NSTATE.sf in sfs)) NSTATE.sf = "100" in sfs ? "100" : Object.keys(sfs)[0];
  document.getElementById("nightly-filters").replaceChildren(el("div", { class: "frow" },
    nSeg("Hardware", NTOPO, NSTATE.topo, (k) => (NSTATE.topo = k), true),
    nSeg("Benchmark", NSUITES, NSTATE.suite, (k) => (NSTATE.suite = k), true),
    sfs && Object.keys(sfs).length > 1 ? nSeg("Scale", sfs, NSTATE.sf, (k) => (NSTATE.sf = k), true) : null,
    nSeg("Protocol", { warm: "Warm", cold: "Cold" }, NSTATE.phase, (k) => (NSTATE.phase = k)),
    nSeg("Measure", { sum: "Total time", geo: "Geometric mean" }, NSTATE.metric, (k) => (NSTATE.metric = k))));
  const pts = series(nKey());
  const chartCard = document.getElementById("nightly-chart");
  const name = NSTATE.suite === "clickbench" ? "ClickBench" : `${NSUITES[NSTATE.suite]} SF=${NSTATE.sf}`;
  if (!pts.length) {
    chartCard.replaceChildren(el("p", { class: "card-note", text: `No nightly run has measured ${name} on this hardware yet.` }));
  } else {
    const last = pts[pts.length - 1];
    chartCard.replaceChildren(
      el("div", { class: "card-head" }, el("h2", { text: name }), el("span", { class: "tag", text: NIGHTLY.topologies[NSTATE.topo] || NTOPO[NSTATE.topo] }),
        el("span", { class: "headline" }, "Latest ", el("b", { text: fmtS(last.v) }), ` at ${short(last.run.sha)}`)),
      el("div", { class: "nchart" }, nChart(pts)),
      el("div", { class: "card-foot" }, el("span", { text: `${NSTATE.phase === "warm" ? "Warm" : "Cold"} · ${NSTATE.metric === "sum" ? "total time to run every statement once" : "geometric mean of the per-statement times"} · each point is one night's build of main, by its commit · dashed lines are releases · click a point for its statements · shorter is faster` })));
  }
  document.getElementById("nightly-table").replaceChildren(el("div", { class: "board one" }, nTable()));
  nQuery(document.getElementById("nightly-query"));
  const det = document.getElementById("nightly-detail");
  if (pts.length) nDetail(det, NSTATE.run && pts.some((p) => p.run.run === NSTATE.run) ? NSTATE.run : (NSTATE.run = pts[pts.length - 1].run.run));
  else det.replaceChildren();
  const last = NIGHTLY.runs[NIGHTLY.runs.length - 1];
  document.getElementById("nightly-note").replaceChildren(
    `Lakeserve's main, built and measured every night on the hardware above (SF=1000 on Mondays), against the same Iceberg tables. Last run ${day(last.date)}, at `,
    el("a", { href: commitUrl(last.sha), target: "_blank", rel: "noopener", text: short(last.sha) }), ". ",
    el("a", { href: `${NIGHTLY.bench_repo}/tree/main/nightly`, target: "_blank", rel: "noopener", text: "How it runs ↗" }));
}

async function nightlyPage() {
  const sec = document.getElementById("nightly");
  const p = new URLSearchParams(location.search);
  NBASE = p.get("nightly") || (DATA.meta && DATA.meta.nightly) || "";
  if (!sec || !NBASE) return;
  if (!NBASE.endsWith("/")) NBASE += "/";
  try {
    const r = await fetch(`${NBASE}index.json`, { cache: "no-cache" });
    if (!r.ok) return;
    NIGHTLY = await r.json();
  } catch (e) { return; }
  if (!NIGHTLY.runs || !NIGHTLY.runs.length) return;
  NIGHTLY.runs.sort((a, b) => when(a) - when(b) || a.date.localeCompare(b.date));
  if (state && state.suite in NSUITES) NSTATE.suite = state.suite;
  if (state && state.sf) NSTATE.sf = state.sf;
  if (p.get("nq")) NSTATE.query = p.get("nq");  // a statement's history, as /bench?bench=tpcds&sf=100&nq=q67#nightly
  sec.hidden = false;
  nRender();
}
