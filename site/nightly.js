"use strict";
// "Lakeserve over time": every nightly run of Lakeserve's main (nightly/ in this repository), from the index.json the
// Nightly workflow publishes, by commit, with the releases marked. Uses el, svg, hover, showTip and fmtS of app.js.

const NSTATE = { topo: "single", suite: "tpcds", sf: "100", phase: "warm", metric: "sum", run: null, query: null, all: false };
const NTOPO = { single: "Single node", multi: "Multi-node" };
const NSUITES = { tpch: "TPC-H", tpcds: "TPC-DS", clickbench: "ClickBench" };
// The protocols a run has per statement (orchestrate.py cell_of), and where a history entry keeps each: its value, and
// the fastest and slowest of the runs it is the median of. cold_median is the median of the cold passes after the
// first, each on servers started afresh with their caches emptied; the first pass, which reads objects S3 hasn't served
// for a day, varies from night to night by more than most changes do, so it is shown apart, as "Cold, first run".
// cold_each is a last pass with every server restarted, its caches emptied, before each statement, as ClickBench's cold
// runs are: no statement finds what the one before it read.
const NPHASES = {
  warm: { name: "Warm", label: "warm, median", at: [1, 2, 3], runs: "warm runs",
          foot: "Warm · the median of the warm runs, with the fastest and slowest of them" },
  cold_median: { name: "Cold", label: "cold, median", at: [4, 5, 6], runs: "cold runs after the first",
                 foot: "Cold · the median of the cold runs after the first, each after every server restarted with its caches emptied, with the fastest and slowest of them" },
  cold: { name: "Cold, first run", label: "cold, first run", at: [0, null, null], runs: null,
          foot: "Cold, first run · the first run after every server restarted with its caches emptied, the protocol of the published comparison" },
  cold_each: { name: "Cold, each statement", label: "cold, each statement", at: [7, null, null], runs: null,
               foot: "Cold, each statement · every server restarted with its caches and the OS page cache emptied before each statement, as ClickBench's cold runs are" },
};
let NIGHTLY = null, NBASE = "";
const nDetails = new Map();

const nKey = () => `${NSTATE.topo}/${NSTATE.suite}/${NSTATE.suite === "clickbench" ? "1" : NSTATE.sf}`;
const short = (sha) => (sha || "").slice(0, 9);
// A run is named by its commit, or by its release tag where the public history has no commit for it (0.1.10).
const rname = (run) => (run.sha ? short(run.sha) : run.ref || "?");
const runUrl = (run) => (run.sha ? commitUrl(run.sha) : `${NIGHTLY.lakeserve_repo}/blob/main/CHANGELOG.md`);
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
// fastest and slowest warm run); a point with err is drawn as a failure at the top. Releases are dashed lines. refs
// {label, family, v, title, rows, off} are other engines' times, level across the chart; one marked off isn't drawn.
function lineChart(points, label, refs = []) {
  const W = 1140, H = 300, left = 58, right = 18, top = 28, bottom = 34;
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": label });
  // One slot a run, in commit order, as bench.vortex.dev places commits: points, dates and releases line up.
  const n = points.length;
  const slot = (W - left - right) / Math.max(n, 1);
  const xi = (i) => left + slot * (i + 0.5);
  points.forEach((p, i) => { p.x = xi(i); });
  const vals = points.filter((p) => !p.err).flatMap((p) => [p.v, p.hi].filter((v) => v != null));
  const drawn = refs.filter((r) => !r.off && r.v != null);
  const ymax = Math.max(vals.length ? Math.max(...vals) : 0, ...drawn.map((r) => r.v), 0) * 1.18 || 1;
  const step = niceStep(ymax / 5);
  const ytop = Math.ceil(ymax / step) * step;
  const y = (v) => top + (1 - v / ytop) * (H - top - bottom);
  for (let v = 0; v <= ymax + 1e-9; v += step) {
    root.append(svg("line", { class: v ? "grid" : "axis", x1: left, x2: W - right, y1: y(v), y2: y(v) }));
    root.append(svg("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end", text: v ? fmtS(v) : "0" }));
  }
  // Each run's date under its point, as many as fit.
  const every = Math.max(1, Math.ceil(n / 12));
  points.forEach((p, i) => {
    if ((n - 1 - i) % every) return;  // keep the latest run's date
    root.append(svg("text", { x: p.x, y: H - 12, "text-anchor": "middle", text: new Date(p.t).toISOString().slice(5, 10) }));
  });
  // A release at the first run whose commit is the release's or later: the first build that has it.
  // Where several releases come before the same run (the first run of a series that starts after them), the latest.
  const marks = new Map();
  for (const r of (NIGHTLY.releases || [])) {
    const rt = new Date(r.commit_date || r.date).getTime();
    if (!rt) continue;
    const i = points.findIndex((p) => (r.sha && p.sha === r.sha) || p.ref === r.tag || p.t >= rt);
    if (i < 0 || (i === 0 && points[0].t - rt > 31 * 864e5)) continue;
    if (!marks.has(i) || rt >= marks.get(i).rt) marks.set(i, { r, rt });
  }
  for (const [i, { r }] of marks) {
    const at = points[i].x;
    const g = svg("g", { class: "release" });
    g.append(svg("line", { x1: at, x2: at, y1: top - 10, y2: H - bottom }));
    g.append(svg("text", { x: at + 4, y: top - 14, text: r.tag }));
    const hit = svg("rect", { class: "hit", x: at - 5, y: top - 24, width: 10 + r.tag.length * 7, height: 14 });
    g.append(hit);
    const first = points[i];
    hover(hit, (e) => showTip(e, r.tag, [{ label: "released", value: day(r.date) }, { label: "release commit", value: r.sha ? short(r.sha) : "before the public history" },
      { label: "first run with it", value: `${first.name} · ${day(new Date(first.t).toISOString())}` }]));
    hit.addEventListener("click", () => window.open(releaseUrl(r.tag), "_blank", "noopener"));
    root.append(g);
  }
  // The other engines, under Lakeserve's line: a dashed level line each, named at its right end; labels that would
  // overlap are pushed down, in the order of the lines.
  let below = -Infinity;
  for (const r of drawn.slice().sort((a, b) => b.v - a.v)) {
    const ry = y(r.v), ly = Math.max(ry - 5, below + 12);
    below = ly;
    const g = svg("g", { class: "ref", style: `--c:var(--c-${r.family})` });
    g.append(svg("line", { x1: left, x2: W - right, y1: ry, y2: ry }));
    g.append(svg("text", { x: W - right - 4, y: ly, "text-anchor": "end", text: `${r.label} ${fmtS(r.v)}` }));
    const hit = svg("rect", { class: "hit", x: left, y: ry - 5, width: W - right - left, height: 10 });
    g.append(hit);
    hover(hit, (e) => showTip(e, r.title, r.rows));
    root.append(g);
  }
  const ok = points.filter((p) => !p.err);
  root.append(svg("path", { class: "trend", d: ok.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(1)},${y(p.v).toFixed(1)}`).join("") }));
  for (const p of points) {
    const cx = p.x, cy = p.err ? top + 4 : y(p.v);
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
      t: when(p.run), sha: p.run.sha, ref: p.run.ref, name: rname(p.run), v: p.v, sel: p.run.run === NSTATE.run, warn: errs > 0,
      title: `${rname(p.run)} · ${day(p.run.commit_date || p.run.date)}`,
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

// The other engines at statement q of the current cell: their published times (data.json, the results/ the comparison
// shows), on the same hardware class, scale and protocol. They aren't measured every night, so each is one level line.
function rivals(q) {
  const sf = NSTATE.suite === "clickbench" ? "1" : NSTATE.sf;
  const sc = DATA && DATA.suites[NSTATE.suite] && DATA.suites[NSTATE.suite].scales[sf];
  if (!sc) return [];
  const out = [];
  for (const [t, c] of Object.entries(sc.targets)) {
    const s = DATA.targets[t];
    if (!s || s.family === "lakeserve" || (s.class !== NSTATE.topo && s.class !== "both")) continue;
    // They ran the published protocol, one cold pass: there is no median of cold passes to compare with.
    const v = c.values[NSTATE.phase] && c.values[NSTATE.phase][q];
    const err = c.errors && c.errors[NSTATE.phase] && c.errors[NSTATE.phase][q];
    if (v == null && !err) continue;
    out.push({ label: s.label, family: s.family, hw: s.vcpu == null ? s.nodes : `${s.nodes} · ${s.vcpu} vCPU`, v: v == null ? null : v, err: err || null });
  }
  return out.sort((a, b) => (a.v == null ? Infinity : a.v) - (b.v == null ? Infinity : b.v));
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
  if (NIGHTLY) nSync();
  if (!q) { host.hidden = true; host.replaceChildren(); return; }
  host.hidden = false;
  const key = nKey(), h = await historyOf(key);
  if (!h) { host.replaceChildren(el("p", { class: "card-note", text: "This cell's statement history isn't published yet." })); return; }
  const qs = [...new Set(h.runs.flatMap((r) => Object.keys(r.q)))].sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)) || a.localeCompare(b));
  const ph = NPHASES[NSTATE.phase], [vi, li, hi] = ph.at;
  const pts = h.runs.filter((r) => r.q[q] != null).map((r) => {
    const e = r.q[q];
    const err = !Array.isArray(e);
    return { run: r, err, v: err ? null : e[vi], lo: !err && li != null ? e[li] : null, hi: !err && hi != null ? e[hi] : null, msg: err ? e.error : "" };
  }).filter((p) => p.err || p.v != null);
  const subjects = Object.fromEntries(NIGHTLY.runs.map((r) => [r.run, r.subject]));
  const sel = el("select", { onchange: (e) => { NSTATE.query = e.target.value; nQuery(host); } },
    qs.map((x) => el("option", { value: x, text: x, selected: x === q })));
  const close = el("button", { type: "button", class: "ghost more", onclick: () => { NSTATE.query = null; nQuery(host); }, text: "Close ✕" });
  const name = NSTATE.suite === "clickbench" ? "ClickBench" : `${NSUITES[NSTATE.suite]} SF=${NSTATE.sf}`;
  const ok = pts.filter((p) => !p.err), last = ok[ok.length - 1];
  // An engine over 3 times Lakeserve's slowest run would flatten Lakeserve's line: it's named in the legend instead.
  const lsMax = Math.max(0, ...ok.map((p) => p.v));
  const refs = rivals(q).map((r) => ({
    ...r, off: r.v != null && lsMax > 0 && r.v > lsMax * 3,
    title: `${q} · ${r.label}`,
    rows: [{ label: r.hw, value: "" },
      { label: ph.label, value: r.err ? `failed: ${r.err.slice(0, 60)}` : fmtS(r.v), color: `var(--c-${r.family})` },
      ...(last && r.v != null ? [{ label: `Lakeserve at ${rname(last.run)}`, value: `${fmtS(last.v)} · ${r.v >= last.v ? `${fmtX(r.v / Math.max(last.v, 0.001))} faster` : `${fmtX(last.v / Math.max(r.v, 0.001))} slower`}`, color: "var(--c-lakeserve)" }] : []),
      { label: "measured", value: `as published, results ${DATA.meta.commit_short}` }],
  }));
  const fastest = refs.find((r) => r.v != null);
  const legend = refs.length ? el("div", { class: "legend nq-legend" },
    el("span", {}, el("i", { class: "line", style: "background:var(--c-lakeserve)" }), "Lakeserve, each night's build"),
    refs.map((r) => el("span", { title: r.err || "" }, el("i", { class: "dash", style: `color:var(--c-${r.family})` }),
      `${r.label} ${r.err ? "failed" : fmtS(r.v)}${r.off ? " (above the chart)" : ""}`)),
    el("span", { class: "quiet", text: `other engines as published (results ${DATA.meta.commit_short}), not measured nightly` })) : null;
  const chart = pts.length ? lineChart(pts.map((p, i) => {
    const prev = ok[ok.indexOf(p) - 1];
    return {
      t: when(p.run), sha: p.run.sha, ref: p.run.ref, name: rname(p.run), v: p.v, lo: p.lo, hi: p.hi, err: p.err, sel: p.run.run === NSTATE.run,
      title: `${q} · ${rname(p.run)} · ${day(p.run.commit_date || p.run.date)}`,
      rows: p.err ? [{ label: "failed", value: "" }, { label: p.msg.slice(0, 80), value: "" }] : [
        { label: subjects[p.run.run] ? subjects[p.run.run].slice(0, 60) : "", value: "" },
        { label: ph.label, value: fmtS(p.v), color: "var(--c-lakeserve)" },
        ...(ph.runs && p.lo != null ? [{ label: `${ph.runs}, fastest to slowest`, value: `${fmtS(p.lo)} – ${fmtS(p.hi)}` }] : []),
        { label: "vs the run before", value: prev ? pct(p.v, prev.v) : "–" }],
      click: () => { NSTATE.run = p.run.run; nRender(); },
    };
  }), `${q} over time`, refs) : el("p", { class: "card-note", text: `No run has ${q} in this cell.` });
  host.replaceChildren(
    el("div", { class: "card-head" }, el("h2", { class: "mono", text: `${q} over time` }),
      el("span", { class: "tag", text: `${name} · ${NTOPO[NSTATE.topo]}` }),
      el("span", { class: "headline" }, last ? el("span", {}, "Latest ", el("b", { text: fmtS(last.v) }), ` at ${rname(last.run)}`,
        fastest ? ` · ${fastest.label} ${fmtS(fastest.v)}` : "") : null)),
    el("div", { class: "controls nq-controls" }, "Statement", sel, close),
    el("div", { class: "nchart" }, chart),
    legend || "",
    el("div", { class: "card-foot" }, el("span", { text: `${ph.foot} · each point is one night's build of main · click a point for that run's statements` })));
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
        el("td", { class: "c" }, el("a", { href: runUrl(last.run), target: "_blank", rel: "noopener", text: rname(last.run), onclick: (e) => e.stopPropagation() })),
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
    const err = s.error || (NSTATE.phase === "cold_each" ? s.cold_each_error : null);
    return { q, a, b, r: a != null && b != null ? a / b : null, err, changed };
  }).sort((x, y) => (y.err ? 1e9 : y.r == null ? 0 : Math.abs(Math.log(y.r)) * Math.max(y.a, y.b))
                  - (x.err ? 1e9 : x.r == null ? 0 : Math.abs(Math.log(x.r)) * Math.max(x.a, x.b)));
  const run = pts[i].run;
  const h = await historyOf(nKey());
  const trend = (q) => {
    if (!h) return [];
    const k = NPHASES[NSTATE.phase].at[0];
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
    el("div", { class: "card-head nd-head" }, el("h2", { text: rname(run) }),
      el("span", { class: "tag" }, el("a", { href: runUrl(run), target: "_blank", rel: "noopener", text: run.subject || "commit ↗" })),
      el("span", { class: "headline", text: prev ? `against ${rname(pts[i - 1].run)}, the run before` : "the first run of this cell" })),
    el("div", { class: "nd-body" }, el("table", { class: "lb nd" },
      el("thead", {}, el("tr", {}, ["Statement", "This run", "Run before", "Change", "Over time", ""].map((x) => el("th", { text: x })))),
      el("tbody", {}, shown.map((r) => el("tr", { class: "row" + (r.q === NSTATE.query ? " sel" : ""), title: `${r.q} over time`, onclick: () => open(r.q) },
        el("td", { class: "nm", text: r.q }),
        el("td", { class: "v", text: r.err ? "failed" : fmtS(r.a) }),
        el("td", { class: "v", text: fmtS(r.b) }),
        el("td", { class: "d " + (r.r == null ? "" : r.r > 1.1 ? "worse" : r.r < 0.9 ? "better" : ""), text: r.r == null ? "–" : pct(r.a, r.b) }),
        el("td", { class: "sp" }, spark(trend(r.q))),
        el("td", { class: "c", title: r.err || "", text: r.err ? r.err.slice(0, 80) : r.changed ? "answer changed" : "" })))))),
    el("div", { class: "card-foot" }, el("span", { text: `${rows.length} statements, ${NSTATE.all ? "all" : "the 25 that changed most"} shown, by how much they changed (${NPHASES[NSTATE.phase].label}) · click one for its history · raw results: runs/${runId}.json` }), toggle));
}

function nRender() {
  const sec = document.getElementById("nightly");
  if (!sec || !NIGHTLY) return;
  nSync();
  const sfs = NSTATE.suite === "clickbench" ? null : Object.fromEntries(["1", "10", "100", "1000"]
    .filter((sf) => NIGHTLY.runs.some((r) => r.cells[`${NSTATE.topo}/${NSTATE.suite}/${sf}`])).map((sf) => [sf, `SF=${sf}`]));
  if (sfs && !(NSTATE.sf in sfs)) NSTATE.sf = "100" in sfs ? "100" : Object.keys(sfs)[0];
  document.getElementById("nightly-filters").replaceChildren(el("div", { class: "frow" },
    nSeg("Hardware", NTOPO, NSTATE.topo, (k) => (NSTATE.topo = k), true),
    nSeg("Benchmark", NSUITES, NSTATE.suite, (k) => (NSTATE.suite = k), true),
    sfs && Object.keys(sfs).length > 1 ? nSeg("Scale", sfs, NSTATE.sf, (k) => (NSTATE.sf = k), true) : null,
    nSeg("Protocol", Object.fromEntries(Object.entries(NPHASES).map(([k, v]) => [k, v.name])), NSTATE.phase, (k) => (NSTATE.phase = k)),
    nSeg("Measure", { sum: "Total time", geo: "Geometric mean" }, NSTATE.metric, (k) => (NSTATE.metric = k))));
  const pts = series(nKey());
  const chartCard = document.getElementById("nightly-chart");
  const name = NSTATE.suite === "clickbench" ? "ClickBench" : `${NSUITES[NSTATE.suite]} SF=${NSTATE.sf}`;
  if (!pts.length) {
    chartCard.replaceChildren(el("p", { class: "card-note", text: NSTATE.phase === "cold_median"
      ? `No nightly run of ${name} on this hardware has repeated its cold pass yet: "Cold, first run" has the runs before.`
      : NSTATE.phase === "cold_each"
        ? `No nightly run of ${name} on this hardware has restarted its servers before each statement yet: "Cold, first run" has the runs before.`
        : `No nightly run has measured ${name} on this hardware yet.` }));
  } else {
    const last = pts[pts.length - 1];
    chartCard.replaceChildren(
      el("div", { class: "card-head" }, el("h2", { text: name }), el("span", { class: "tag", text: NIGHTLY.topologies[NSTATE.topo] || NTOPO[NSTATE.topo] }),
        el("span", { class: "headline" }, "Latest ", el("b", { text: fmtS(last.v) }), ` at ${rname(last.run)}`)),
      el("div", { class: "nchart" }, nChart(pts)),
      el("div", { class: "card-foot" }, el("span", { text: `${NPHASES[NSTATE.phase].name} · ${NSTATE.metric === "sum" ? "total time to run every statement once" : "geometric mean of the per-statement times"} · each point is one night's build of main, by its commit · dashed lines mark the first run with each release · click a point for its statements · shorter is faster` })));
  }
  document.getElementById("nightly-table").replaceChildren(el("div", { class: "board one" }, nTable()));
  nQuery(document.getElementById("nightly-query"));
  const det = document.getElementById("nightly-detail");
  if (pts.length) nDetail(det, NSTATE.run && pts.some((p) => p.run.run === NSTATE.run) ? NSTATE.run : (NSTATE.run = pts[pts.length - 1].run.run));
  else det.replaceChildren();
  const last = NIGHTLY.runs[NIGHTLY.runs.length - 1];
  document.getElementById("nightly-note").replaceChildren(
    `Lakeserve's main, built and measured every night on the hardware and Iceberg tables of the `, el("a", { href: "./", text: "published results" }),
    `: ClickBench, TPC-H and TPC-DS at SF=1 to 100, and SF=1000 on Mondays. Last run ${day(last.date)}, at `,
    el("a", { href: runUrl(last), target: "_blank", rel: "noopener", text: rname(last) }), ". ",
    el("a", { href: `${NIGHTLY.bench_repo}/tree/main/nightly`, target: "_blank", rel: "noopener", text: "How it runs ↗" }));
}

// The page's state in its URL, so a view can be linked: /bench/nightly?bench=tpcds&sf=100&hw=multi&q=q67
function nReadUrl(p) {
  if (p.get("bench") in NSUITES) NSTATE.suite = p.get("bench");
  if (p.get("sf")) NSTATE.sf = p.get("sf");
  if (p.get("hw") in NTOPO) NSTATE.topo = p.get("hw");
  if (p.get("protocol") in NPHASES) NSTATE.phase = p.get("protocol");
  if (p.get("measure") === "geo") NSTATE.metric = "geo";
  NSTATE.query = p.get("q") || p.get("nq") || null;
  NSTATE.run = p.get("run") || null;
}
function nSync() {
  const p = new URLSearchParams(location.search);
  const set = (k, v, dflt) => (v && v !== dflt ? p.set(k, v) : p.delete(k));
  set("bench", NSTATE.suite); set("sf", NSTATE.suite === "clickbench" ? null : NSTATE.sf); set("hw", NSTATE.topo, "single");
  set("protocol", NSTATE.phase, "warm"); set("measure", NSTATE.metric, "sum"); set("q", NSTATE.query); p.delete("nq");
  history.replaceState(null, "", location.pathname + (p.toString() ? "?" + p : "") + location.hash);
}

async function nightlyPage() {
  const p = new URLSearchParams(location.search);
  NBASE = p.get("nightly") || (DATA.meta && DATA.meta.nightly) || "";
  const note = document.getElementById("nightly-note");
  const empty = (text) => { note.textContent = text; document.getElementById("nightly-chart").hidden = true;
    document.getElementById("nightly-table").hidden = true; document.getElementById("nightly-detail").hidden = true; };
  if (!NBASE) return empty("No nightly runs are published for this site.");
  if (!NBASE.endsWith("/")) NBASE += "/";
  try {
    const r = await fetch(`${NBASE}index.json`, { cache: "no-cache" });
    if (!r.ok) return empty("The first nightly run hasn't been published yet.");
    NIGHTLY = await r.json();
  } catch (e) { return empty("The nightly runs couldn't be loaded."); }
  if (!NIGHTLY.runs || !NIGHTLY.runs.length) return empty("The first nightly run hasn't been published yet.");
  NIGHTLY.runs.sort((a, b) => when(a) - when(b) || a.date.localeCompare(b.date));
  nReadUrl(p);
  nRender();
  const m = DATA.meta;
  document.getElementById("meta").replaceChildren("Runs published by the ", el("a", { href: `${NIGHTLY.bench_repo}/tree/main/nightly`, text: "Nightly workflow" }),
    ` · index updated ${day(NIGHTLY.updated)} · `, el("a", { href: "methodology.html", text: "Methodology" }));
}
