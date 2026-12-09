"use strict";
// Renders data.json (written by site/build.py): one benchmark, one scale factor, one protocol at a time, as two
// separate comparisons of like hardware: single node and multi-node.

const SVGNS = "http://www.w3.org/2000/svg";
const state = { suite: "tpch", sf: "100", phase: "warm", metric: "sum", best: false };
const METRICS = { sum: "Total time", geo: "Geometric mean" };
const METRIC_NOTE = { sum: "total time to run every statement once", geo: "geometric mean of the per-statement times" };
const open = new Map();
let DATA = null;

function el(tag, attrs, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k === "text") n.textContent = v;
    else if (k === "style") n.style.cssText = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) n.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return n;
}
function svg(tag, attrs) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null) continue;
    if (k === "text") n.textContent = v; else n.setAttribute(k, v);
  }
  return n;
}
const T = (t) => DATA.targets[t];
const isLs = (t) => T(t).family === "lakeserve";
const label = (t) => T(t).label;
const color = (t) => `var(--c-${T(t).family})`;
const dither = (t) => `url(#dith-${T(t).family})`;
function fmtS(s) {
  if (s == null) return "–";
  if (s < 10) return s.toFixed(s < 1 ? 3 : 2) + " s";
  if (s < 100) return s.toFixed(1) + " s";
  return Math.round(s).toLocaleString("en-US") + " s";
}
const fmtX = (r) => (r >= 100 ? Math.round(r) : r >= 10 ? r.toFixed(1) : r.toFixed(2)) + "×";
const ghUrl = (rel) => `${DATA.meta.repo}/blob/${DATA.meta.commit}/${rel}`;
const isBest = (t) => !!T(t).synthetic;
const hwText = (t) => isBest(t) ? bestNote(t) : T(t).vcpu == null ? `${T(t).nodes} · size not published` : `${T(t).nodes} · ${T(t).vcpu} vCPU · ${T(t).mem_gib} GiB`;

const tip = document.getElementById("tooltip");
function showTip(evt, title, rows) {
  tip.replaceChildren(el("div", { class: "tt-title", text: title }));
  for (const r of rows) {
    const key = el("span", { class: "tt-key" });
    if (r.color) { const i = el("i"); i.style.background = r.color; key.append(i); }
    key.append(r.label);
    tip.append(el("div", { class: "tt-row" }, key, el("b", { text: r.value })));
  }
  tip.hidden = false;
  moveTip(evt);
}
function moveTip(evt) {
  let x = evt.clientX, y = evt.clientY;
  if (x == null || evt.type === "focus") { const b = evt.target.getBoundingClientRect(); x = b.right; y = b.top; }
  const w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.min(x + 14, window.innerWidth - w - 8) + "px";
  tip.style.top = (y + 14 + h > window.innerHeight ? y - h - 10 : y + 14) + "px";
}
function hover(node, fn) {
  node.setAttribute("tabindex", "0");
  node.addEventListener("pointerenter", fn);
  node.addEventListener("pointermove", moveTip);
  node.addEventListener("pointerleave", () => (tip.hidden = true));
  node.addEventListener("focus", fn);
  node.addEventListener("blur", () => (tip.hidden = true));
}
function setupChrome() {
  document.getElementById("repo-link").href = DATA.meta.repo;
  document.getElementById("theme").onclick = () => {
    const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem("ls-bench-theme", t); } catch (e) {}
  };
}

// ---------- one comparison ----------

function current() { return DATA.suites[state.suite].scales[state.sf]; }

// A target with min_sf (ClickHouse MergeTree) isn't part of the comparison below that scale factor.
function shown(t) {
  const m = DATA.targets[t].min_sf;
  return !m || state.suite === "clickbench" || Number(state.sf) >= m;
}

// Statements a target failed or timed out on in the current protocol; they're left out of every total of the card.
function failures(t) {
  const c = current().targets[t];
  const errs = (c && c.errors && c.errors[state.phase]) || {};
  const qs = Object.keys(errs).sort((a, b) => parseInt(a.slice(1)) - parseInt(b.slice(1)) || a.localeCompare(b));
  const timedOut = qs.filter((q) => /time(d)?[ _]?out/i.test(errs[q]));
  return { failed: qs.filter((q) => !timedOut.includes(q)), timedOut };
}

function failText(t) {
  const f = failures(t), n = f.failed.length + f.timedOut.length;
  return n ? ` · ${n} failed†` : "";
}

function leaderboard(title, ids, value, fmt, dnf = {}) {
  const have = ids.filter((t) => value(t) != null).sort((a, b) => value(a) - value(b));
  const best = have.length ? value(have[0]) : null, max = Math.max(...have.map(value));
  const rows = have.map((t) => el("tr", { class: isBest(t) ? "best" : isLs(t) ? "ls" : null },
    el("td", { class: "nm" }, label(t), el("span", { class: "hwm", text: hwText(t) + failText(t) })),
    el("td", { class: "bar" }, el("div", { class: "dbar", style: `width:${Math.max(1.5, (value(t) / max) * 100)}%;--c:${color(t)}` })),
    el("td", { class: "v", text: fmt(value(t)) }),
    el("td", { class: "x", text: fmtX(value(t) / best) })));
  for (const t of ids.filter((x) => value(x) == null && shown(x))) {
    const failed = t in dnf;
    rows.push(el("tr", { class: failed ? "na failed" : "na" },
      el("td", { class: "nm" }, label(t), el("span", { class: "hwm", text: failed ? hwText(t) : "not run yet" })),
      el("td", { class: "bar" }), el("td", { class: "v", text: failed ? "did not finish*" : "–" }), el("td", { class: "x" })));
  }
  return el("div", {}, el("h3", { text: title }), el("table", { class: "lb" }, el("tbody", {}, rows)));
}

function headline(ids, value) {
  const ls = ids.find((t) => isLs(t) && value(t) != null);
  const rival = ids.filter((t) => !isLs(t) && !isBest(t) && value(t) != null).sort((a, b) => value(a) - value(b))[0];
  if (!ls || !rival) return null;
  const r = value(rival) / value(ls);
  return r >= 1
    ? el("span", {}, "Lakeserve ", el("b", { text: fmtX(r) }), ` faster than ${label(rival)}${state.metric === "sum" ? " over the suite" : " per typical query"}`)
    : el("span", {}, `${label(rival)} `, el("b", { text: fmtX(1 / r) }), ` faster than Lakeserve${state.metric === "sum" ? " over the suite" : " per typical query"}`);
}

function classCard(cls) {
  const sc = current(), common = sc.common[cls], summ = sc.summary[cls];
  const id = `${state.suite}-sf${state.sf}-${cls}`;
  const ids = Object.keys(DATA.targets).filter((t) => (T(t).class === cls || T(t).class === "both") && !isBest(t));
  if (state.best) ids.push(bestTarget(cls));
  const val = (m) => (t) => summ[t] && summ[t][state.phase] && summ[t][state.phase][m];
  const isOpen = open.get(cls) || false;
  const expanded = el("div", { class: "expanded", hidden: !isOpen });
  const more = el("button", { type: "button", class: "ghost more" });
  const setOpen = (v) => {
    open.set(cls, v);
    more.textContent = v ? "Hide per-query charts ▴" : `Per-query charts (${common.length}) ▾`;
    expanded.hidden = !v;
    if (v && !expanded.childNodes.length) charts(expanded, cls, ids.filter((t) => sc.targets[t] && sc.targets[t].values[state.phase]));
  };
  more.onclick = () => setOpen(expanded.hidden);
  const head = el("div", { class: "card-head", onclick: (e) => { if (e.target.tagName !== "A") setOpen(expanded.hidden); } },
    el("h2", { text: DATA.classes[cls].label }), el("span", { class: "tag", text: DATA.classes[cls].detail }),
    el("span", { class: "headline" }, headline(ids, val(state.metric))));
  const dnf = Object.fromEntries(Object.entries(sc.dnf || {}).filter(([t]) => ids.includes(t)));
  // Run, but failed in this protocol a statement every engine answers: no total, and the statements say why.
  for (const t of ids) {
    if (t in dnf || val(state.metric)(t) != null || !sc.targets[t]) continue;
    const f = failures(t), parts = [];
    const missed = (q) => common.includes(q);
    if (f.failed.some(missed)) parts.push(`failed ${f.failed.filter(missed).join(", ")}`);
    if (f.timedOut.some(missed)) parts.push(`timed out on ${f.timedOut.filter(missed).join(", ")} (over 300 s)`);
    if (parts.length) dnf[t] = `${parts.join("; ")} under ${DATA.phases[state.phase]}, so it has no total over the statements every engine answers.`;
  }
  const board = el("div", { class: "board one" }, leaderboard(METRICS[state.metric], ids, val(state.metric), fmtS, dnf));
  const notes = Object.entries(dnf).map(([t, note]) => el("p", { class: "card-note", text: `* ${label(t)}: ${note}` }));
  for (const t of ids) {
    if (!(summ[t] && summ[t][state.phase])) continue;
    const f = failures(t);
    if (!f.failed.length && !f.timedOut.length) continue;
    const parts = [];
    if (f.failed.length) parts.push(`failed ${f.failed.join(", ")}`);
    if (f.timedOut.length) parts.push(`timed out on ${f.timedOut.join(", ")} (over 300 s)`);
    notes.push(el("p", { class: "card-note", text: `† ${label(t)} (${hwText(t).split(" · ")[0]}) ${parts.join("; ")}: left out of every total above.` }));
  }
  if (state.best) notes.push(el("p", { class: "card-note", text: `${label(BEST(cls))}: per statement, the fastest time of any engine on this hardware that reads open tables in object storage (the Iceberg tables, or Databricks' Delta copy of them; not ClickHouse's MergeTree on local disk), over the same ${common.length} statements. No engine ran it: it is what one engine would take if it matched the fastest on every statement, and the 1× while it is shown.` }));
  const c = el("section", { class: "card", id }, head, board,
    el("div", { class: "card-foot" }, el("span", { text: `${DATA.phases[state.phase]} · ${METRIC_NOTE[state.metric]}, over the ${common.length} statements every engine answers · shorter is faster` }), more),
    ...notes, expanded);
  c._setOpen = setOpen;
  setOpen(isOpen);
  return c;
}

function charts(host, cls, ids) {
  const sc = current(), phase = state.phase, common = sc.common[cls], summ = sc.summary[cls];
  const v = (t) => sc.targets[t].values[phase];
  const ls = ids.find(isLs) || ids[0];
  const others = ids.filter((t) => t !== ls);
  if (ls && others.length) {
    const g = (t) => summ[t][phase] ? summ[t][phase].geo : Infinity;
    const key = "cmp:" + T(ls).class;
    let o = open.get(key);
    if (!others.includes(o)) o = others.slice().sort((a, b) => g(a) - g(b))[0];
    const sel = el("select", {}, others.map((t) => el("option", { value: t, text: label(t), selected: t === o })));
    const holder = el("div");
    const draw = () => { open.set(key, sel.value); holder.replaceChildren(ratioChart(common, v(ls), v(sel.value), ls, sel.value)); };
    sel.onchange = draw;
    host.append(el("div", { class: "controls" }, `Every statement: ${label(ls)} against`, sel), holder);
    draw();
  }
  const grid = el("div", { class: "grid-charts" });
  const engines = ids.filter((t) => !isBest(t));
  for (const q of common) grid.append(miniChart(q, engines, v));
  host.append(grid);
  host.append(el("div", { class: "foot-links" }, "Source:",
    engines.map((t) => el("a", { href: (phase === "cold_each" && sc.targets[t].cold_each_file ? ghUrl(sc.targets[t].cold_each_file) : null) || sc.targets[t].url || ghUrl(sc.targets[t].file), title: Object.entries(sc.targets[t].where).map(([k, x]) => `${k}=${x}`).join(", "), text: `${label(t)} ↗` })),
    el("button", { type: "button", onclick: () => downloadCsv(`${state.suite}-sf${state.sf}-${T(ids[0]).class}-${phase}.csv`, ["statement", ...ids.map(label)], common.map((q) => [q, ...ids.map((t) => v(t)[q])])) }, "Download CSV")));
}

function ratioChart(qs, va, vb, ta, tb) {
  const la = label(ta), lb = label(tb);
  const items = qs.map((q) => ({ q, a: va[q], b: vb[q], r: Math.max(vb[q], 0.01) / Math.max(va[q], 0.01) })).sort((x, y) => y.r - x.r);
  const W = 1140, left = 44, right = 4, top = 18, bottom = 24, unit = 22;
  const up = Math.max(1, Math.ceil(Math.log2(Math.max(...items.map((i) => i.r)))));
  const dn = Math.max(1, Math.ceil(-Math.log2(Math.min(...items.map((i) => i.r)))));
  const H = top + (up + dn) * unit + bottom, y0 = top + up * unit;
  const y = (r) => y0 - Math.log2(r) * unit;
  const band = (W - left - right) / items.length, bw = Math.max(2, Math.min(22, band - 2));
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": `Per-statement time, ${lb} over ${la}` });
  const step = Math.max(up, dn) > 5 ? 2 : 1;
  for (let e = -dn; e <= up; e++) {
    if (e % step) continue;
    root.append(svg("line", { class: e ? "grid" : "axis", x1: left, x2: W - right, y1: y(2 ** e), y2: y(2 ** e) }));
    root.append(svg("text", { x: left - 6, y: y(2 ** e) + 4, "text-anchor": "end", text: (2 ** Math.abs(e)) + "×" }));
  }
  const wins = items.filter((i) => i.r >= 1).length;
  // Against the theoretical best, nothing is faster: a statement at 1× is one where the engine is the fastest.
  const vsBest = isBest(tb);
  root.append(svg("text", { x: W - right, y: top - 6, "text-anchor": "end", text: vsBest ? `${la} the fastest · ${wins} of ${items.length}` : `▲ ${la} faster · ${wins} of ${items.length}` }));
  root.append(svg("text", { x: W - right, y: H - 6, "text-anchor": "end", text: vsBest ? `▼ another engine faster · ${items.length - wins}` : `▼ ${lb} faster · ${items.length - wins}` }));
  items.forEach((it, i) => {
    const cx = left + i * band + band / 2, yy = y(it.r), isUp = it.r >= 1;
    const hit = svg("rect", { class: "hit", x: left + i * band, y: top, width: band, height: H - top - bottom });
    root.append(hit, svg("rect", { class: "mark", x: cx - bw / 2, y: isUp ? yy : y0, width: bw, height: Math.max(1, Math.abs(yy - y0)), fill: isUp ? dither(ta) : dither(tb) }));
    const fastest = isBest(tb) ? current().targets[tb].from[state.phase][it.q] : null;
    hover(hit, (e) => showTip(e, it.q, [
      { label: la, value: fmtS(it.a), color: color(ta) }, { label: lb, value: fmtS(it.b), color: color(tb) },
      ...(fastest ? [{ label: "fastest", value: label(fastest), color: color(fastest) }] : []),
      fastest ? { label: fastest === ta ? `${la} is the best` : `${la} from the best`, value: fastest === ta ? "1.00×" : fmtX(1 / it.r) }
              : { label: isUp ? `${la} faster` : `${lb} faster`, value: fmtX(isUp ? it.r : 1 / it.r) }]));
  });
  return root;
}

function miniChart(q, ids, v) {
  const rows = ids.map((t) => ({ t, x: v(t)[q] })).filter((r) => r.x != null);
  const W = 360, rowH = 16, right = 58, lw = 150, H = rows.length * rowH + 2;
  const max = Math.max(...rows.map((r) => r.x)), best = Math.min(...rows.map((r) => r.x));
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img", "aria-label": `${q} time per engine` });
  rows.forEach((r, i) => {
    const y = i * rowH + 2;
    const hit = svg("rect", { class: "hit", x: 0, y, width: W, height: rowH });
    root.append(svg("text", { class: "name" + (isLs(r.t) ? " ls" : ""), x: 0, y: y + rowH - 5, text: label(r.t) }));
    root.append(hit, svg("rect", { class: "mark", x: lw, y: y + 3, width: Math.max(1.5, (r.x / max) * (W - right - lw - 8)), height: rowH - 7, fill: dither(r.t) }));
    root.append(svg("text", { class: r.x === best ? "ink" : null, x: W, y: y + rowH - 5, "text-anchor": "end", text: fmtS(r.x) }));
    hover(hit, (e) => showTip(e, q, rows.map((x) => ({ label: label(x.t), value: `${fmtS(x.x)}  ${fmtX(x.x / best)}`, color: color(x.t) }))));
  });
  return el("div", { class: "mini" }, el("h4", { text: q }), root);
}

function downloadCsv(name, header, rows) {
  const esc = (x) => (/[",\n]/.test(String(x ?? "")) ? `"${String(x).replace(/"/g, '""')}"` : String(x ?? ""));
  const a = el("a", { href: URL.createObjectURL(new Blob([[header, ...rows].map((r) => r.map(esc).join(",")).join("\n") + "\n"], { type: "text/csv" })), download: name });
  document.body.append(a); a.click(); a.remove();
}

// ---------- the theoretical best ----------

// A north star per hardware class, shown only with ?best=1 in the URL (no control on the page): not an engine, but per statement the
// fastest time of any engine of the class that reads open tables in object storage ("lake" in build.py: every engine
// but ClickHouse's MergeTree on local disk), over the statements every engine answers. While shown it is the 1×, so
// each engine reads as how far it is from the best that any of them did on each statement.
const BEST = (cls) => `best-${cls}`;
function bestTarget(cls) {
  const id = BEST(cls), sc = current(), common = sc.common[cls];
  DATA.targets[id] = { label: "Theoretical best", family: "best", class: cls, synthetic: true, nodes: "", vcpu: null };
  const members = Object.keys(sc.targets).filter((t) => T(t).lake && !isBest(t) && (T(t).class === cls || T(t).class === "both") && shown(t));
  const values = {}, from = {};
  for (const p of Object.keys(DATA.phases)) {
    const best = {}, who = {};
    for (const q of common) {
      for (const t of members) {
        const x = sc.targets[t].values[p] && sc.targets[t].values[p][q];
        if (x != null && (best[q] == null || x < best[q])) { best[q] = x; who[q] = t; }
      }
    }
    if (common.length && common.every((q) => q in best)) { values[p] = best; from[p] = who; }
  }
  sc.targets[id] = { values, errors: {}, from, where: {}, members };
  sc.summary[cls][id] = Object.fromEntries(Object.entries(values).map(([p, v]) => {
    const xs = common.map((q) => v[q]);
    return [p, { geo: geomean(xs), sum: xs.reduce((a, b) => a + b, 0) }];
  }));
  return id;
}
// Under the best's name: how many statements each engine was the fastest on, most first.
function bestNote(t) {
  const c = current().targets[t], who = c && c.from[state.phase];
  if (!who) return "the fastest engine per statement";
  const n = {};
  for (const e of Object.values(who)) n[e] = (n[e] || 0) + 1;
  return "fastest per statement: " + Object.entries(n).sort((a, b) => b[1] - a[1]).map(([e, k]) => `${label(e)} ${k}`).join(" · ");
}

// ---------- Lakeserve from the nightly runs ----------

// Lakeserve's numbers follow the Nightly workflow (nightly/README.md): per suite, scale and topology, the latest run, by
// commit, of main or of a release whose topology finished. The other engines' numbers stay those of data.json, and
// every comparison is recomputed from them as build.py computes it. Without the nightly runs, data.json's stand.
const LS_TARGET = { single: "ls-single", multi: "ls-4w" };

const qnum = (q) => parseInt(q.replace(/\D/g, "") || "0", 10);
const qcmp = (a, b) => qnum(a) - qnum(b) || (a < b ? -1 : a > b ? 1 : 0);
const geomean = (xs) => (xs.length ? Math.exp(xs.reduce((s, v) => s + Math.log(Math.max(v, 0.01)), 0) / xs.length) : null);

async function getJson(url, opts = {}) {
  const r = await fetch(url, { ...opts, signal: AbortSignal.timeout(6000) });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

// A nightly cell (orchestrate.py cell_of) in build.py's collect() shape: values and errors per protocol. A run without
// cold_each (before 2026-12-08) keeps the cold_each of before (data.json's), from the same hardware and tables.
function nightlyTarget(cell, run, base, before) {
  const values = { cold: {}, warm: {}, cold_each: {} }, errors = { cold: {}, warm: {}, cold_each: {} }, digests = {};
  for (const [q, st] of Object.entries(cell.statements)) {
    for (const p of ["cold", "warm", "cold_each"]) {
      if (st[p] != null) values[p][q] = st[p];
      else if (st.error) errors[p][q] = st.error;
      else if (p === "cold_each" && st.cold_each_error) errors[p][q] = st.cold_each_error;
    }
    if (st.digests) digests[q] = st.digests;
  }
  for (const p of ["cold", "warm", "cold_each"]) if (!Object.keys(values[p]).length) delete values[p];
  const kept = !values.cold_each && before && before.values.cold_each;
  if (kept) {
    values.cold_each = before.values.cold_each;
    errors.cold_each = (before.errors && before.errors.cold_each) || {};
  }
  const info = { run: run.run, sha: run.sha, ref: run.ref, date: run.date, commit_date: run.commit_date };
  const out = { url: `${base}runs/${run.run}.json`, where: { run: run.run }, values, errors, digests, run: info };
  if (kept) Object.assign(out, { cold_each_file: before.cold_each_file, cold_each_version: before.cold_each_version });
  return out;
}

// build.py build_suite(): per hardware class, the statements every engine answers and each engine's totals over them.
function summarize(sc) {
  sc.common = {}; sc.summary = {};
  for (const cls of Object.keys(DATA.classes)) {
    const members = Object.keys(sc.targets).filter((t) => T(t).class === cls || T(t).class === "both");
    // As build.py's COMPARED: cold_each, measured apart for some engines, doesn't narrow the comparison.
    const answered = members.flatMap((t) => Object.entries(sc.targets[t].values).filter(([p]) => p !== "cold_each").map(([, v]) => new Set(Object.keys(v))));
    const common = answered.length ? [...answered[0]].filter((q) => answered.every((s) => s.has(q))).sort(qcmp) : [];
    sc.common[cls] = common;
    sc.summary[cls] = {};
    for (const t of members) {
      sc.summary[cls][t] = {};
      for (const [p, vals] of Object.entries(sc.targets[t].values)) {
        const xs = common.filter((q) => q in vals).map((q) => vals[q]);
        if (xs.length === common.length) sc.summary[cls][t][p] = { geo: geomean(xs), sum: xs.reduce((a, b) => a + b, 0) };
      }
    }
  }
}

// The statements a suite and scale has: every statement any engine of data.json timed or failed there.
function expectedStatements(suite, sf) {
  const sc = DATA.suites[suite] && DATA.suites[suite].scales[sf];
  const out = new Set();
  for (const c of Object.values((sc && sc.targets) || {})) {
    for (const v of Object.values(c.values || {})) Object.keys(v).forEach((q) => out.add(q));
    for (const v of Object.values(c.errors || {})) Object.keys(v).forEach((q) => out.add(q));
  }
  return out;
}

// A cell is shown only whole: every statement has its cold time and warm median, or an error. A job that stopped part
// way still uploads what it ran, and its topology still ends "done", so a part of a suite would otherwise narrow every
// engine's comparison to the statements it reached.
function complete(cell, expected) {
  const st = cell.statements || {};
  if (!expected.size) return Object.keys(st).length > 0;
  for (const q of expected) {
    const s = st[q];
    if (!s || !(s.error || (s.cold != null && s.warm != null))) return false;
  }
  return true;
}

async function loadNightly() {
  let base = DATA.meta.nightly;
  if (!base) return;
  if (!base.endsWith("/")) base += "/";
  const index = await getJson(`${base}index.json`, { cache: "no-cache" });
  const releases = new Set((index.releases || []).map((r) => r.tag));
  // index.json lists the runs oldest commit first (a commit measured twice: oldest run first); newest first here. A
  // branch measured by hand is charted on Over time, but isn't Lakeserve's to show here.
  const runs = (index.runs || []).filter((r) => r.ref === "main" || releases.has(r.ref)).reverse();
  const files = new Map();
  const runFile = (id) => {
    if (!files.has(id)) files.set(id, getJson(`${base}runs/${id}.json`).catch(() => null));
    return files.get(id);
  };
  // Per suite, scale and topology, the newest run with the whole cell: SF 1, 10 and 100 run every night, and SF 1000
  // only in the weekly runs, so a cell shows the latest nightly or the latest weekly run.
  const keys = [...new Set(runs.flatMap((r) => Object.keys(r.cells || {})))];
  const picks = await Promise.all(keys.map(async (key) => {
    const [topo, suite, sf] = key.split("/");
    if (!LS_TARGET[topo] || !DATA.suites[suite]) return null;
    const expected = expectedStatements(suite, sf);
    for (const run of runs) {
      const sum = run.cells && run.cells[key];
      // Every statement has a cold time or an error: the index alone rules out most partial cells.
      if (!sum || (expected.size && ((sum.cold && sum.cold.n) || 0) + (sum.errors || 0) < expected.size)) continue;
      const file = await runFile(run.run);
      const cell = file && file.cells && file.cells[key];
      if (cell && complete(cell, expected)) return { key, run, cell };
    }
    return null;
  }));
  const touched = new Set();
  for (const p of picks) {
    if (!p) continue;
    const [topo, suite, sf] = p.key.split("/");
    const scales = DATA.suites[suite].scales;
    scales[sf] = scales[sf] || { common: {}, targets: {}, summary: {}, dnf: {} };
    scales[sf].targets[LS_TARGET[topo]] = nightlyTarget(p.cell, p.run, base, scales[sf].targets[LS_TARGET[topo]]);
    if (scales[sf].dnf) delete scales[sf].dnf[LS_TARGET[topo]];
    touched.add(scales[sf]);
  }
  touched.forEach(summarize);
  for (const s of Object.values(DATA.suites)) {
    s.scales = Object.fromEntries(Object.entries(s.scales).sort(([a], [b]) => Number(a) - Number(b)));
  }
}

// The Lakeserve build a class shows at the current suite and scale: its nightly or weekly run, or data.json's version.
function lsBuild(cls) {
  const t = LS_TARGET[cls], c = current().targets[t];
  // cold_each measured by another build than the cold and warm passes (data.json's "main-<sha>"): that build.
  const each = state.phase === "cold_each" && c && c.cold_each_version && /^main-([0-9a-f]+)$/.exec(c.cold_each_version);
  if (each) return { name: "main", sha: each[1], date: null, nightly: false };
  if (c && c.run) {
    const cadence = state.suite !== "clickbench" && Number(state.sf) >= 1000 ? "weekly" : "nightly";
    return { name: c.run.ref === "main" ? "main" : c.run.ref.replace(/^v/, ""), sha: c.run.sha,
             date: (c.run.date || "").slice(0, 10), cadence, nightly: true };
  }
  return { name: T(t).version, sha: T(t).commit, date: null, nightly: false };
}

function buildNote(b) {
  const m = DATA.meta;
  return [`Lakeserve ${b.name}`,
    b.sha ? el("a", { href: `${m.lakeserve_repo}/commit/${b.sha}`, rel: "noopener", text: b.sha.slice(0, 9) }) : null,
    b.date ? el("a", { href: "nightly.html", text: `${b.cadence} ${b.date}` }) : null];
}

// ---------- page ----------

function seg(title, options, selected, pick) {
  return el("div", { class: "fgroup" }, el("span", { class: "flabel", text: title }),
    el("div", { class: "seg", role: "radiogroup", "aria-label": title }, Object.entries(options).map(([k, v]) =>
      el("button", { type: "button", role: "radio", "aria-checked": String(k === selected), onclick: () => { pick(k); sync(); render(); } }, v))));
}
function render() {
  const suite = DATA.suites[state.suite];
  if (!suite.scales[state.sf]) state.sf = Object.keys(suite.scales).includes("100") ? "100" : Object.keys(suite.scales)[0];
  const scales = Object.fromEntries(Object.keys(suite.scales).map((s) => [s, `SF=${s}`]));
  document.getElementById("filters").replaceChildren(el("div", { class: "frow" },
    seg("Benchmark", Object.fromEntries(Object.entries(DATA.suites).map(([k, s]) => [k, s.label])), state.suite, (k) => (state.suite = k)),
    Object.keys(scales).length > 1 ? seg("Scale", scales, state.sf, (k) => (state.sf = k)) : null,
    seg("Protocol", DATA.phases, state.phase, (k) => (state.phase = k)),
    seg("Measure", METRICS, state.metric, (k) => (state.metric = k))));
  const m = DATA.meta, single = lsBuild("single"), multi = lsBuild("multi");
  const same = single.name === multi.name && single.sha === multi.sha && single.date === multi.date;
  const builds = same ? buildNote(single)
    : [...buildNote(single), " (single node) · ", ...buildNote(multi), " (multi-node)"];
  document.getElementById("suite-note").replaceChildren(
    `${suite.label}: ${suite.statements}${Object.keys(scales).length > 1 ? `, scale factor ${state.sf}` : ""}. `,
    el("span", { class: "build" }, ...builds,
      single.nightly || multi.nightly ? " · other engines' results " : " · results ",
      el("a", { href: `${m.repo}/tree/${m.commit}/results`, rel: "noopener", text: m.commit_short }),
      " · ", el("a", { href: "nightly.html", text: "main over time →" })));
  document.getElementById("groups").replaceChildren(classCard("single"), classCard("multi"));
}
function sync() {
  const p = new URLSearchParams({ bench: state.suite, sf: state.sf, protocol: state.phase });
  if (state.metric !== "sum") p.set("measure", state.metric);
  if (state.best) p.set("best", "1");
  history.replaceState(null, "", location.pathname + "?" + p + location.hash);
}
function readUrl() {
  const p = new URLSearchParams(location.search);
  if (p.get("bench") in DATA.suites) state.suite = p.get("bench");
  if (p.get("sf")) state.sf = p.get("sf");
  if (p.get("protocol") in DATA.phases) state.phase = p.get("protocol");
  if (p.get("measure") in METRICS) state.metric = p.get("measure");
  state.best = p.get("best") === "1";
}

function benchPage() {
  readUrl();
  render();
  const m = DATA.meta;
  const nightly = Object.values(DATA.suites).some((s) => Object.values(s.scales).some((sc) => Object.values(LS_TARGET).some((t) => sc.targets[t] && sc.targets[t].run)));
  document.getElementById("meta").replaceChildren("Computed from ", el("a", { href: `${m.repo}/tree/${m.commit}/results`, text: `results/ at ${m.commit_short}` }),
    ` · ${m.commit_date} · `, nightly ? el("a", { href: "nightly.html", text: "Lakeserve from its latest nightly run" }) : null,
    nightly ? " · " : null, el("a", { href: "methodology.html", text: "Methodology" }));
}

function methodologyPage() {
  const m = DATA.meta;
  document.getElementById("engines").replaceChildren(
    el("thead", {}, el("tr", {}, ["Class", "Engine", "Version", "Machines", "Data"].map((h) => el("th", { text: h })))),
    el("tbody", {}, Object.entries(DATA.targets).filter(([, s]) => !s.synthetic).map(([t, s]) => el("tr", {}, el("td", { text: s.class === "both" ? "Both" : DATA.classes[s.class].label }), el("td", { text: s.label }),
      el("td", { text: s.version }), el("td", { text: hwText(t) }), el("td", { text: s.storage })))));
  document.getElementById("repro").textContent =
    `git clone ${m.repo}\ncd lakeserve-benchmarks\npython3 site/build.py --print tpch 100 single warm\npython3 site/build.py --serve`;
  document.getElementById("sources").replaceChildren(el("thead", {}, el("tr", {}, el("th", { text: "File" }), el("th", { text: "SHA-256" }))),
    el("tbody", {}, Object.entries(DATA.files).map(([f, info]) => el("tr", {}, el("td", {}, el("a", { href: ghUrl(f), text: f })), el("td", { class: "hash", text: info.sha256 })))));
  document.getElementById("meta").replaceChildren("data ", el("a", { href: `${m.repo}/tree/${m.commit}/results`, text: m.commit_short }), ` · ${m.commit_date}`);
}

async function main() {
  DATA = await (await fetch("data.json")).json();
  setupChrome();
  const page = document.body.dataset.page;
  if (page === "methodology") methodologyPage();
  else if (page === "nightly") nightlyPage();
  else {
    // The comparison waits for the nightly runs (a few seconds at most) rather than redrawing Lakeserve's bars.
    try { await loadNightly(); } catch (e) { console.warn("nightly runs not loaded; Lakeserve from data.json", e); }
    benchPage();
  }
}
// The tables build.py wrote into the page stay hidden while the charts load, and show if they can't.
main().catch((e) => { document.documentElement.classList.remove("js"); throw e; });
