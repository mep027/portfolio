# =============================================================================
# Sonja_dashboard.py
#
# Draws the results as D3 charts in a layout modeled on the Cargo "Basic Grid"
# template: a text column on the left (title, chart list, downloads) and a
# two-column grid of frames on the right, one chart per frame.
#
#   show_dashboard(chart_data)  -> renders inside Streamlit
#   render_dashboard_html(...)  -> the same page as an HTML string
#
# chart_data comes from Sonja_text_analysis.build_chart_data().
# D3 and JSZip load from public CDNs in the viewer's browser.
# =============================================================================
import json
from datetime import date

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="__FONT_URL__">
<style>
  :root {
    --ink: rgba(0, 0, 0, 0.85);
    --ink-2: rgba(0, 0, 0, 0.6);
    --ink-3: rgba(0, 0, 0, 0.4);
    --rule: rgba(0, 0, 0, 0.15);
    --font: "ABC Arizona Flare", "Arizona Flare", "Fraunces", Georgia, serif;
    --bg: __BG__;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; background: var(--bg); }
  body {
    font-family: var(--font);
    font-size: 1.05rem;
    font-weight: 300;
    line-height: 1.25;
    color: var(--ink);
    font-variation-settings: "SOFT" 100, "WONK" 0;
  }
  a { color: var(--ink); text-decoration: none; }
  a:active, button:active { opacity: 0.7; }
  .layout { display: flex; align-items: flex-start; min-height: 100vh; }
  .side {
    position: sticky; top: 0; flex: 0 0 25%; min-width: 230px;
    height: 100vh; padding: 0.9rem 1rem 1rem;
    display: flex; flex-direction: column;
  }
  .side p { margin: 0; }
  .side .gap { height: 1.2em; }
  .side .meta { color: var(--ink); }
  .side nav a { display: block; }
  .side nav a:hover, .side button:hover { opacity: 0.6; }
  .side button {
    all: unset; cursor: pointer; display: block; font: inherit; color: var(--ink);
  }
  .side button[disabled] { opacity: 0.4; cursor: default; }
  .side .foot { margin-top: auto; font-size: 0.8rem; font-weight: 300; }
  .side > p:first-child { font-weight: 400; font-size: 1.35rem; margin-bottom: 0.15em; }
  .grid {
    flex: 1; display: grid; grid-template-columns: 1fr 1fr;
    gap: 1.3rem 1rem; padding: 0.9rem 1rem 3rem 0;
  }
  .frame { margin: 0; scroll-margin-top: 0.9rem; }
  .frame svg { display: block; width: 100%; height: auto; background: #fff; border-radius: 4px; }
  .caption {
    font-size: 0.8rem; font-weight: 300; margin-top: 0.75em;
    display: flex; justify-content: space-between; gap: 1rem; align-items: baseline;
  }
  .caption .controls button {
    all: unset; cursor: pointer; margin-left: 0.6em; color: var(--ink-3);
  }
  .caption .controls button.on { color: var(--ink); text-decoration: underline; }
  .caption a { text-decoration: underline; cursor: pointer; white-space: nowrap; }
  .tip {
    position: fixed; pointer-events: none; z-index: 10; opacity: 0;
    background: rgba(0, 0, 0, 0.82); color: #fff; border-radius: 0.5rem;
    padding: 0.45rem 0.7rem; font-size: 0.8rem; font-weight: 300; max-width: 18rem;
    transition: opacity 80ms ease-in-out;
  }
  .status { font-size: 0.8rem; font-weight: 300; color: var(--ink-2); min-height: 1em; }
  /* the search frame spans both columns: bar on top, chart left, quotes right */
  .frame.wide { grid-column: 1 / -1; display: grid; grid-template-columns: 1.7fr 1fr; gap: 0 1rem; }
  .frame.wide .searchbar { grid-column: 1 / -1; margin-bottom: 0.8rem; }
  .frame.wide .caption { grid-column: 1; }
  .searchbar form { display: flex; gap: 0.5rem; max-width: 34rem; }
  .searchbar input { flex: 1; min-width: 0; font: inherit; color: var(--ink); background: rgba(255,255,255,0.8); border: 1px solid rgba(0,0,0,0.3); border-radius: 10em; padding: 0.3em 1em; }
  .searchbar button { font: inherit; font-size: 0.85rem; color: var(--ink); cursor: pointer; background: transparent; border: 1px solid rgba(0,0,0,0.35); border-radius: 10em; padding: 0.2em 0.8em; }
  .searchbar form button { background: rgba(0,0,0,0.85); color: #fff; }
  .searchbar input:focus-visible, .searchbar button:focus-visible { outline: 2px solid #257de0; outline-offset: 2px; }
  .chips { display: flex; flex-wrap: wrap; gap: 0.3rem 1.2rem; margin: 0.7rem 0 0.5rem; font-size: 0.9rem; min-height: 1.5em; }
  .chip i, .quotes i { display: inline-block; width: 0.65em; height: 0.65em; border-radius: 50%; margin-right: 0.4em; }
  .chip b, .quotes b { font-weight: 600; }
  .chip button { border: 0; padding: 0 0.4em; font-size: 1rem; }
  .quick { display: flex; flex-wrap: wrap; align-items: center; gap: 0.35rem; font-size: 0.85rem; }
  .quotes { background: rgba(255,255,255,0.55); border-radius: 4px; padding: 0.9rem 1rem; position: relative; min-height: 14rem; }
  .quotes .qlist { position: absolute; inset: 2.6rem 1rem 0.9rem; overflow-y: auto; }
  .quotes p { margin: 0 0 0.8em; font-size: 0.9rem; } .quotes .qh { font-weight: 400; }
  .quotes .who { color: var(--ink-2); font-size: 0.8rem; } .quotes .who a { text-decoration: underline; }
  /* embedded next to the app's own left column */
  body.no-side .layout { display: block; min-height: 0; }
  body.no-side .side { position: static; height: auto; width: auto; min-width: 0;
    flex-direction: row; flex-wrap: wrap; gap: 0 1.4rem; padding: 0 0 0.9rem; }
  body.no-side .side > p:not(.status), body.no-side .side nav, body.no-side .side .gap,
  body.no-side .side .foot { display: none; }
  body.no-side .side button { text-decoration: underline; font-size: 0.8rem; font-weight: 300; }
  body.no-side .grid { padding: 0 0 3rem; }
  @media (max-width: 900px) {
    .layout { display: block; }
    .side { position: static; height: auto; width: 100%; }
    .side .foot { margin-top: 1.2em; }
    .grid { grid-template-columns: 1fr; padding: 0 1rem 2rem; }
    .frame.wide { grid-template-columns: 1fr; }
    .quotes { min-height: 20rem; margin-top: 0.8rem; }
  }
</style>
</head>
<body class="__BODYCLASS__">
<div class="layout">
  <aside class="side">
    <p>__TITLE__</p>
    <p class="meta" id="meta"></p>
    <div class="gap"></div>
    <nav id="nav"></nav>
    <div class="gap"></div>
    <button id="dl-all" type="button">Download all graphs (PNG)</button>
    <button id="dl-sheet" type="button">Download as one sheet (PNG)</button>
    <p class="status" id="status"></p>
    <p class="foot">Sonja Content Pipeline &copy; __YEAR__</p>
  </aside>
  <main class="grid" id="grid"></main>
</div>
<div class="tip" id="tip"></div>

<script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js"></script>
<script>
const DATA = __DATA__;
const RUN_DATE = "__DATE__";

// ---------------------------------------------------------------- constants
const W = 900, H = 600;               // every chart's coordinate space (3:2 frame)
const EXPORT_SCALE = 3;               // PNG = 2700 x 1800 px
const FONT = '"ABC Arizona Flare", "Arizona Flare", "Fraunces", Georgia, serif';
const FONT_URL = "__FONT_URL__";
const PAGE_BG = "__BG__";
const INK = "rgba(0,0,0,0.85)", INK2 = "rgba(0,0,0,0.6)", INK3 = "rgba(0,0,0,0.4)";
const GRID = "rgba(0,0,0,0.08)", BAR = "rgba(0,0,0,0.72)";
const NEG = "#ec4647", NEU = "#9c9c9c", POS = "#257de0";   // diverging: red / gray / blue
const SENT = { negative: NEG, neutral: NEU, positive: POS };
const polColor = d3.scaleLinear().domain([-1, 0, 1]).range([NEG, "#b4b4b4", POS])
                   .interpolate(d3.interpolateLab).clamp(true);
const fmtPol = v => (v == null ? "n/a" : (v > 0 ? "+" : "") + v.toFixed(2));
const fmtInt = d3.format(",");
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

// ---------------------------------------------------------------- tooltip
const tip = document.getElementById("tip");
function showTip(ev, html) {
  tip.innerHTML = html; tip.style.opacity = 1;
  const pad = 14, r = tip.getBoundingClientRect();
  let x = ev.clientX + pad, y = ev.clientY + pad;
  if (x + r.width > window.innerWidth - 8) x = ev.clientX - r.width - pad;
  if (y + r.height > window.innerHeight - 8) y = ev.clientY - r.height - pad;
  tip.style.left = x + "px"; tip.style.top = y + "px";
}
function hideTip() { tip.style.opacity = 0; }
function hover(sel, html) {
  sel.style("cursor", "default")
     .on("mousemove", (ev, d) => showTip(ev, html(d)))
     .on("mouseleave", hideTip);
}

// ---------------------------------------------------------------- frame + helpers
const CHARTS = [];   // {id, title, svg}

function makeFrame(id, title, subtitle, opts = {}) {
  const fig = d3.select("#grid").append("figure").attr("class", "frame").attr("id", id);
  const svg = fig.append("svg")
    .attr("xmlns", "http://www.w3.org/2000/svg")
    .attr("viewBox", `0 0 ${W} ${H}`)
    .attr("font-family", FONT);
  // styles live INSIDE the svg so the exported PNG looks the same as the page
  svg.append("style").text(
    `text{font-family:${FONT};fill:${INK};font-weight:300;font-variation-settings:"SOFT" 100,"WONK" 0}
     .t{font-size:29px;font-weight:400}.s{font-size:17px;fill:${INK2}}
     .ax text{font-size:15px;fill:${INK2}}.ax path,.ax line{stroke:none}
     .lbl{font-size:15px}.note{font-size:14px;fill:${INK3}}`);
  svg.append("rect").attr("width", W).attr("height", H).attr("fill", "#fff");
  svg.append("text").attr("class", "t").attr("x", 32).attr("y", 50).text(title);
  if (subtitle) svg.append("text").attr("class", "s").attr("x", 32).attr("y", 78).text(subtitle);

  const cap = fig.append("figcaption").attr("class", "caption");
  cap.append("span").attr("class", "controls");
  cap.append("a").text("Download PNG").on("click", () => downloadOne(id));

  d3.select("#nav").append("a").attr("href", "#" + id).text(title)
    .on("click", ev => { ev.preventDefault(); document.getElementById(id).scrollIntoView({behavior: "smooth"}); });
  CHARTS.push({ id, title, svg: svg.node() });
  return { svg, fig, cap };
}

function note(svg, text) {
  svg.append("text").attr("class", "note").attr("x", 32).attr("y", H - 20).text(text);
}

function empty(svg, msg) {
  svg.append("text").attr("x", W / 2).attr("y", H / 2).attr("text-anchor", "middle")
     .attr("fill", INK3).style("font-size", "18px").text(msg);
}

// horizontal bar with a 4px rounded end at the data side, square at the baseline
function hbar(x0, x1, y, h, r = 4) {
  const w = x1 - x0, s = Math.sign(w) || 1, aw = Math.abs(w);
  r = Math.min(r, aw, h / 2);
  if (aw < 0.5) return "";
  return `M${x0},${y}H${x1 - s * r}Q${x1},${y} ${x1},${y + r}V${y + h - r}Q${x1},${y + h} ${x1 - s * r},${y + h}H${x0}Z`;
}
// vertical bar, rounded at the top
function vbar(x, y0, y1, w, r = 4) {
  const h = y0 - y1; r = Math.min(r, w / 2, Math.max(h, 0));
  if (h < 0.5) return "";
  return `M${x},${y0}V${y1 + r}Q${x},${y1} ${x + r},${y1}H${x + w - r}Q${x + w},${y1} ${x + w},${y1 + r}V${y0}Z`;
}

function bandEnd(n, top, bottom, step = 48) { return Math.min(bottom, top + n * step); }
function trunc(s, n) { return s.length > n ? s.slice(0, n - 1) + "…" : s; }

// ---------------------------------------------------------------- 1. sentiment
function chartSentiment() {
  const { svg } = makeFrame("sentiment", "Videos by sentiment",
    "Whole-transcript sentiment, one label per video");
  const d = DATA.sentiment; const total = d3.sum(d, v => v.count);
  if (!total) return empty(svg, "No transcripts with sentiment yet");
  const m = { l: 80, r: 80, t: 130, b: 90 };
  const x = d3.scaleBand().domain(d.map(v => v.label)).range([m.l, W - m.r]).paddingInner(0.35).paddingOuter(0.15);
  const y = d3.scaleLinear().domain([0, d3.max(d, v => v.count)]).nice().range([H - m.b, m.t]);
  svg.append("g").selectAll("line").data(y.ticks(4)).join("line")
    .attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y).attr("stroke", GRID);
  svg.append("g").attr("class", "ax").selectAll("text").data(y.ticks(4)).join("text")
    .attr("x", m.l - 12).attr("y", v => y(v) + 5).attr("text-anchor", "end").text(fmtInt);
  const bars = svg.append("g").selectAll("path").data(d).join("path")
    .attr("d", v => vbar(x(v.label), y(0), y(v.count), x.bandwidth())).attr("fill", v => SENT[v.label]);
  hover(bars, v => `<b>${v.label}</b><br>${v.count} videos (${Math.round(100 * v.count / total)}%)`);
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl")
    .attr("x", v => x(v.label) + x.bandwidth() / 2).attr("y", v => y(v.count) - 10)
    .attr("text-anchor", "middle").text(v => `${v.count} · ${Math.round(100 * v.count / total)}%`);
  svg.append("g").selectAll("text").data(d).join("text").style("font-size", "17px")
    .attr("x", v => x(v.label) + x.bandwidth() / 2).attr("y", H - m.b + 28)
    .attr("text-anchor", "middle").text(v => v.label[0].toUpperCase() + v.label.slice(1));
  note(svg, `${total} videos. ${DATA.meta.reader || "Model: cardiffnlp Twitter RoBERTa, averaged over 200-word chunks."}`);
}

// ---------------------------------------------------------------- 2. term map
function chartTermMap() {
  const { svg, cap } = makeFrame("terms-map", "Terms: how often said vs. average sentiment",
    "Each dot is a word or phrase; position shows the videos that say it");
  const all = DATA.terms.filter(t => t.polarity != null);
  if (!all.length || !DATA.meta.has_polarity) return empty(svg, "Needs at least 2 videos sharing a term");
  const m = { l: 90, r: 40, t: 120, b: 90 };
  const plot = svg.append("g"), labels = svg.append("g");
  const maxV = d3.max(all, t => t.videos);
  const x = d3.scaleLinear().domain([Math.min(2, maxV) - 0.5, maxV + 0.5]).range([m.l, W - m.r]);
  const y = d3.scaleLinear().domain([-1, 1]).range([H - m.b, m.t]);

  // axes
  const ax = svg.append("g").attr("class", "ax");
  [-1, -0.5, 0, 0.5, 1].forEach(v => {
    plot.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(v)).attr("y2", y(v))
      .attr("stroke", v === 0 ? "rgba(0,0,0,0.3)" : GRID);
    ax.append("text").attr("x", m.l - 12).attr("y", y(v) + 5).attr("text-anchor", "end").text(fmtPol(v).replace("+0.00", "0"));
  });
  x.ticks(Math.min(6, maxV)).filter(Number.isInteger).forEach(v => {
    ax.append("text").attr("x", x(v)).attr("y", H - m.b + 26).attr("text-anchor", "middle").text(v);
  });
  ax.append("text").attr("x", (m.l + W - m.r) / 2).attr("y", H - m.b + 52).attr("text-anchor", "middle")
    .text("Videos that say the term →");
  ax.append("text").attr("transform", `translate(28,${(m.t + H - m.b) / 2}) rotate(-90)`)
    .attr("text-anchor", "middle").text("Avg. sentiment (− neg · + pos)");

  const jitter = t => (((t.term.length * 9301 + 49297) % 233280) / 233280 - 0.5) * 0.5;

  function draw(n) {
    const pts = all.filter(t => !n || t.n === n).slice(0, 60);
    plot.selectAll("circle").remove(); labels.selectAll("*").remove();
    const dots = plot.selectAll("circle.d").data(pts, t => t.term).join("circle").attr("class", "d")
      .attr("cx", t => x(t.videos + jitter(t))).attr("cy", t => y(t.polarity))
      .attr("r", 6).attr("fill", t => polColor(t.polarity)).attr("fill-opacity", 0.9)
      .attr("stroke", "#fff").attr("stroke-width", 2);
    hover(dots, t => `<b>${esc(t.term)}</b><br>${t.videos} videos · said ${t.count}×<br>avg. sentiment ${fmtPol(t.polarity)}<br>TF-IDF ${t.tfidf.toFixed(2)}`);

    // label the most distinctive terms, skipping any that would collide
    const placed = [];
    const fits = b => b.x0 > m.l && b.x1 < W - m.r && b.y0 > m.t - 10 && b.y1 < H - m.b &&
      !placed.some(p => b.x0 < p.x1 && b.x1 > p.x0 && b.y0 < p.y1 && b.y1 > p.y0);
    [...pts].sort((a, b) => b.tfidf - a.tfidf).slice(0, 14).forEach(t => {
      const cx = x(t.videos + jitter(t)), cy = y(t.polarity), w = t.term.length * 8.2 + 4, h = 17;
      const tries = [[cx + 10, cy + 5, "start"], [cx - 10, cy + 5, "end"], [cx, cy - 12, "middle"], [cx, cy + 22, "middle"]];
      for (const [tx, ty, anchor] of tries) {
        const x0 = anchor === "start" ? tx : anchor === "end" ? tx - w : tx - w / 2;
        const b = { x0, x1: x0 + w, y0: ty - 13, y1: ty - 13 + h };
        if (fits(b) && !pts.some(p => { const px = x(p.videos + jitter(p)), py = y(p.polarity);
              return p !== t && px > b.x0 - 4 && px < b.x1 + 4 && py > b.y0 - 4 && py < b.y1 + 4; })) {
          placed.push(b);
          labels.append("text").attr("class", "lbl").attr("x", tx).attr("y", ty).attr("text-anchor", anchor).text(t.term);
          break;
        }
      }
    });
  }
  const ctrl = cap.select(".controls");
  [["All", 0], ["1 word", 1], ["2 words", 2], ["3 words", 3]].forEach(([lab, n], i) => {
    ctrl.append("button").attr("type", "button").classed("on", i === 0).text(lab).on("click", function () {
      ctrl.selectAll("button").classed("on", false); d3.select(this).classed("on", true); draw(n);
    });
  });
  draw(0);
  note(svg, "Top 60 terms by TF-IDF. Labels show the 14 most distinctive. Dots are spread slightly so equal counts don't overlap.");
}

// ---------------------------------------------------------------- 3. top terms
function chartTopTerms() {
  const { svg, cap } = makeFrame("terms-top", "Most distinctive words and phrases",
    "Ranked by TF-IDF: said often, but not in every video");
  if (!DATA.terms.length) return empty(svg, "Needs at least 2 videos sharing a term");
  const m = { l: 250, r: 110, t: 108, b: 50 };
  const g = svg.append("g");
  function draw(n) {
    g.selectAll("*").remove();
    const d = DATA.terms.filter(t => !n || t.n === n).slice(0, 15);
    if (!d.length) { g.append("text").attr("x", W / 2).attr("y", H / 2).attr("text-anchor", "middle").attr("fill", INK3).text("No terms of this length"); return; }
    const y = d3.scaleBand().domain(d.map(t => t.term)).range([m.t, bandEnd(d.length, m.t, H - m.b, 32)]).paddingInner(0.25);
    const x = d3.scaleLinear().domain([0, d3.max(d, t => t.tfidf)]).range([m.l, W - m.r]);
    const bars = g.selectAll("path").data(d).join("path")
      .attr("d", t => hbar(x(0), x(t.tfidf), y(t.term), y.bandwidth()))
      .attr("fill", BAR);
    hover(bars, t => `<b>${esc(t.term)}</b><br>TF-IDF ${t.tfidf.toFixed(2)}<br>${t.videos} videos · said ${t.count}×<br>avg. sentiment ${fmtPol(t.polarity)}`);
    g.selectAll("text.k").data(d).join("text").attr("class", "lbl k")
      .attr("x", m.l - 12).attr("y", t => y(t.term) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(t => trunc(t.term, 26));
    g.selectAll("text.v").data(d).join("text").attr("class", "lbl v").attr("fill", INK2)
      .attr("x", t => x(t.tfidf) + 8).attr("y", t => y(t.term) + y.bandwidth() / 2 + 5).text(t => `${t.videos} videos`);
  }
  const ctrl = cap.select(".controls");
  [["All", 0], ["1 word", 1], ["2 words", 2], ["3 words", 3]].forEach(([lab, n], i) => {
    ctrl.append("button").attr("type", "button").classed("on", i === 0).text(lab).on("click", function () {
      ctrl.selectAll("button").classed("on", false); d3.select(this).classed("on", true); draw(n);
    });
  });
  draw(0);
  note(svg, "TF-IDF summed over videos (sublinear). Stop words, filler and terms in fewer than 2 videos removed.");
}

// ---------------------------------------------------------------- 4. pos vs neg terms
function chartPosNeg() {
  const { svg } = makeFrame("terms-posneg", "Words that set negative and positive videos apart",
    "Class-based TF-IDF: frequent in one group, rarer in the other");
  const neg = (DATA.by_sentiment.negative || []).slice(0, 10);
  const pos = (DATA.by_sentiment.positive || []).slice(0, 10);
  if (!neg.length && !pos.length) return empty(svg, "Needs both positive and negative videos");
  const m = { t: 130, b: 50 }, mid = W / 2, half = 150;
  const rows = Math.max(neg.length, pos.length, 1);
  const y = d3.scaleBand().domain(d3.range(rows)).range([m.t, bandEnd(rows, m.t, H - m.b, 40)]).paddingInner(0.25);
  const maxS = d3.max([...neg, ...pos], d => d.score) || 1;
  const xl = d3.scaleLinear().domain([0, maxS]).range([0, half]);
  svg.append("text").attr("class", "lbl").attr("x", mid - 20).attr("y", m.t - 18).attr("text-anchor", "end")
    .style("font-weight", 400).text("← More in negative videos");
  svg.append("text").attr("class", "lbl").attr("x", mid + 20).attr("y", m.t - 18)
    .style("font-weight", 400).text("More in positive videos →");
  svg.append("line").attr("x1", mid).attr("x2", mid).attr("y1", m.t - 6).attr("y2", H - m.b).attr("stroke", "rgba(0,0,0,0.3)");
  const L = svg.append("g").selectAll("path").data(neg).join("path")
    .attr("d", (d, i) => hbar(mid - 6, mid - 6 - xl(d.score), y(i), y.bandwidth())).attr("fill", NEG);
  const R = svg.append("g").selectAll("path").data(pos).join("path")
    .attr("d", (d, i) => hbar(mid + 6, mid + 6 + xl(d.score), y(i), y.bandwidth())).attr("fill", POS);
  hover(L, d => `<b>${esc(d.term)}</b><br>negative videos · c-TF-IDF ${d.score.toFixed(4)}`);
  hover(R, d => `<b>${esc(d.term)}</b><br>positive videos · c-TF-IDF ${d.score.toFixed(4)}`);
  svg.append("g").selectAll("text").data(neg).join("text").attr("class", "lbl")
    .attr("x", (d, i) => mid - 14 - xl(d.score)).attr("y", (d, i) => y(i) + y.bandwidth() / 2 + 5)
    .attr("text-anchor", "end").text(d => trunc(d.term, 24));
  svg.append("g").selectAll("text").data(pos).join("text").attr("class", "lbl")
    .attr("x", (d, i) => mid + 14 + xl(d.score)).attr("y", (d, i) => y(i) + y.bandwidth() / 2 + 5)
    .text(d => trunc(d.term, 24));
  note(svg, "Neutral videos are left out. Terms must appear in at least 2 videos of their group.");
}

// ---------------------------------------------------------------- 5. categories
function chartCategories() {
  const { svg } = makeFrame("categories", "Sentiment by product category",
    "Videos per category, split by sentiment label");
  const d = DATA.categories;
  if (!d.length) return empty(svg, "No product categories yet");
  const m = { l: 190, r: 120, t: 140, b: 50 };
  const y = d3.scaleBand().domain(d.map(c => c.category)).range([m.t, bandEnd(d.length, m.t, H - m.b, 52)]).paddingInner(0.3);
  const x = d3.scaleLinear().domain([0, d3.max(d, c => c.count)]).range([m.l, W - m.r]);
  const keys = ["negative", "neutral", "positive"];
  // legend (3 series)
  let lx = 32;
  keys.forEach(k => {
    svg.append("rect").attr("x", lx).attr("y", 100).attr("width", 14).attr("height", 14).attr("rx", 3).attr("fill", SENT[k]);
    svg.append("text").attr("class", "lbl").attr("x", lx + 20).attr("y", 112).text(k[0].toUpperCase() + k.slice(1));
    lx += 120;
  });
  const g = svg.append("g");
  d.forEach(c => {
    let acc = 0;
    keys.forEach((k, i) => {
      const v = c[k]; if (!v) return;
      const x0 = x(acc) + (acc ? 1 : 0), x1 = x(acc + v) - 1;
      const isLast = keys.slice(i + 1).every(kk => !c[kk]);
      const seg = g.append("path").datum({ c, k, v })
        .attr("d", isLast ? hbar(x0, x1, y(c.category), y.bandwidth())
                          : `M${x0},${y(c.category)}H${x1}V${y(c.category) + y.bandwidth()}H${x0}Z`)
        .attr("fill", SENT[k]);
      hover(seg, s => `<b>${esc(s.c.category)}</b><br>${s.k}: ${s.v} of ${s.c.count} videos<br>avg. sentiment ${fmtPol(s.c.polarity)}`);
      acc += v;
    });
  });
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl")
    .attr("x", m.l - 12).attr("y", c => y(c.category) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(c => trunc(c.category, 20));
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl").attr("fill", INK2)
    .attr("x", c => x(c.count) + 8).attr("y", c => y(c.category) + y.bandwidth() / 2 + 5)
    .text(c => `${c.count} · avg ${fmtPol(c.polarity)}`);
  note(svg, DATA.meta.reader || "Category from zero-shot classification (BART-MNLI) of the transcript.");
}

// ---------------------------------------------------------------- 6. brands
function chartBrands() {
  const { svg } = makeFrame("brands", "Most-mentioned brands", "Videos that mention each brand");
  const d = DATA.brands;
  if (!d.length) return empty(svg, "No brand mentions found");
  const m = { l: 220, r: 60, t: 108, b: 50 };
  const y = d3.scaleBand().domain(d.map(b => b.brand)).range([m.t, bandEnd(d.length, m.t, H - m.b, 32)]).paddingInner(0.25);
  const x = d3.scaleLinear().domain([0, d3.max(d, b => b.videos)]).range([m.l, W - m.r]);
  const bars = svg.append("g").selectAll("path").data(d).join("path")
    .attr("d", b => hbar(x(0), x(b.videos), y(b.brand), y.bandwidth())).attr("fill", BAR);
  hover(bars, b => `<b>${esc(b.brand)}</b><br>${b.videos} videos`);
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl")
    .attr("x", m.l - 12).attr("y", b => y(b.brand) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(b => trunc(b.brand, 24));
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl").attr("fill", INK2)
    .attr("x", b => x(b.videos) + 8).attr("y", b => y(b.brand) + y.bandwidth() / 2 + 5).text(b => b.videos);
  note(svg, (DATA.meta.reader || "NER (RoBERTa-large).") + " Plus names from the known-brands sheet. Counted once per video.");
}

// ---------------------------------------------------------------- 7. engagement
function chartEngagement() {
  const { svg } = makeFrame("engagement", "Likes vs. sentiment",
    "Each dot is a video; likes on a log scale");
  const d = DATA.engagement;
  if (!d.length) return empty(svg, "No videos with likes and sentiment");
  const m = { l: 100, r: 40, t: 130, b: 90 };
  const x = d3.scaleLinear().domain([-1, 1]).range([m.l, W - m.r]);
  const y = d3.scaleLog().domain([1, Math.max(10, d3.max(d, v => v.likes + 1))]).nice().range([H - m.b, m.t]);
  const ax = svg.append("g").attr("class", "ax");
  y.ticks(5).filter(v => [1, 10, 100, 1e3, 1e4, 1e5, 1e6, 1e7].includes(v)).forEach(v => {
    svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(v)).attr("y2", y(v)).attr("stroke", GRID);
    ax.append("text").attr("x", m.l - 12).attr("y", y(v) + 5).attr("text-anchor", "end").text(d3.format("~s")(v));
  });
  [-1, -0.5, 0, 0.5, 1].forEach(v => {
    if (v === 0) svg.append("line").attr("x1", x(0)).attr("x2", x(0)).attr("y1", m.t).attr("y2", H - m.b).attr("stroke", "rgba(0,0,0,0.3)");
    ax.append("text").attr("x", x(v)).attr("y", H - m.b + 26).attr("text-anchor", "middle").text(fmtPol(v).replace("+0.00", "0"));
  });
  ax.append("text").attr("x", (m.l + W - m.r) / 2).attr("y", H - m.b + 52).attr("text-anchor", "middle").text("Sentiment (− neg · + pos)");
  ax.append("text").attr("transform", `translate(34,${(m.t + H - m.b) / 2}) rotate(-90)`).attr("text-anchor", "middle").text("Likes");
  // legend: filled = not sponsored, ring = sponsored (shape, not color, carries it)
  svg.append("circle").attr("cx", 40).attr("cy", 106).attr("r", 6).attr("fill", INK2);
  svg.append("text").attr("class", "lbl").attr("x", 54).attr("y", 111).text("Not sponsored");
  svg.append("circle").attr("cx", 200).attr("cy", 106).attr("r", 6).attr("fill", "#fff").attr("stroke", INK2).attr("stroke-width", 2.5);
  svg.append("text").attr("class", "lbl").attr("x", 214).attr("y", 111).text("Sponsored");
  const dots = svg.append("g").selectAll("circle").data(d).join("circle")
    .attr("cx", v => x(v.polarity)).attr("cy", v => y(v.likes + 1)).attr("r", 6.5)
    .attr("fill", v => v.sponsored ? "#fff" : polColor(v.polarity))
    .attr("stroke", v => v.sponsored ? polColor(v.polarity) : "#fff")
    .attr("stroke-width", v => v.sponsored ? 2.5 : 2);
  hover(dots, v => `<b>${esc(v.owner || "video")}</b><br>${fmtInt(v.likes)} likes<br>sentiment ${fmtPol(v.polarity)}${v.sponsored ? "<br>sponsored" : ""}`);
  dots.on("click", (ev, v) => { if (/^https?:\/\//.test(v.url)) window.open(v.url, "_blank", "noopener"); });
  note(svg, "Click a dot to open the post. Engagement depends on audience size, so compare within an account when you can.");
}

// ---------------------------------------------------------------- 8. sponsored
function chartSponsored() {
  const { svg } = makeFrame("sponsored", "Sentiment of sponsored vs. other videos",
    "Each dot is a video; the bar marks the group's average");
  const d = DATA.sponsored;
  if (!d.length) return empty(svg, "No sponsorship flags yet");
  const m = { l: 200, r: 50, t: 130, b: 90 };
  const x = d3.scaleLinear().domain([-1, 1]).range([m.l, W - m.r]);
  const y = d3.scaleBand().domain(d.map(g => g.group)).range([m.t, H - m.b]).paddingInner(0.3);
  const ax = svg.append("g").attr("class", "ax");
  [-1, -0.5, 0, 0.5, 1].forEach(v => {
    svg.append("line").attr("x1", x(v)).attr("x2", x(v)).attr("y1", m.t).attr("y2", H - m.b)
      .attr("stroke", v === 0 ? "rgba(0,0,0,0.3)" : GRID);
    ax.append("text").attr("x", x(v)).attr("y", H - m.b + 26).attr("text-anchor", "middle").text(fmtPol(v).replace("+0.00", "0"));
  });
  ax.append("text").attr("x", (m.l + W - m.r) / 2).attr("y", H - m.b + 52).attr("text-anchor", "middle").text("Sentiment (− neg · + pos)");
  d.forEach(g => {
    const cy = y(g.group) + y.bandwidth() / 2;
    svg.append("text").attr("class", "lbl").attr("x", m.l - 16).attr("y", cy - 4).attr("text-anchor", "end").text(g.group);
    svg.append("text").attr("class", "lbl").attr("fill", INK2).attr("x", m.l - 16).attr("y", cy + 16).attr("text-anchor", "end")
      .text(`${g.count} videos · avg ${fmtPol(g.polarity)}`);
    const dots = svg.append("g").selectAll("circle").data(g.values).join("circle")
      .attr("cx", v => x(v)).attr("cy", (v, i) => cy + (((i * 37) % 11) - 5) * (y.bandwidth() / 16))
      .attr("r", 6).attr("fill", v => polColor(v)).attr("fill-opacity", 0.85).attr("stroke", "#fff").attr("stroke-width", 1.5);
    hover(dots, v => `${esc(g.group)}<br>sentiment ${fmtPol(v)}`);
    if (g.polarity != null) svg.append("rect").attr("x", x(g.polarity) - 2).attr("y", cy - y.bandwidth() / 2)
      .attr("width", 4).attr("height", y.bandwidth()).attr("rx", 2).attr("fill", INK);
  });
  note(svg, "Sponsored = paid-partnership flag, affiliate/shop flag, or disclosure words in caption or transcript.");
}

// ---------------------------------------------------------------- 9. topics
function chartTopics() {
  const d = DATA.topics;
  if (!d.length) return;   // topic modeling needs 6+ transcripts
  const { svg } = makeFrame("topics", "Topics found by BERTopic",
    "Videos per topic; color shows the topic's average sentiment");
  const m = { l: 330, r: 110, t: 140, b: 50 };
  const rows = d.slice(0, 12);
  const y = d3.scaleBand().domain(rows.map(t => t.topic)).range([m.t, bandEnd(rows.length, m.t, H - m.b, 36)]).paddingInner(0.25);
  const x = d3.scaleLinear().domain([0, d3.max(rows, t => t.count)]).range([m.l, W - m.r]);
  // diverging legend
  const lg = svg.append("g").attr("transform", "translate(32,98)");
  const grad = svg.append("defs").append("linearGradient").attr("id", "pg");
  [[0, NEG], [0.5, "#b4b4b4"], [1, POS]].forEach(([o, c]) => grad.append("stop").attr("offset", o).attr("stop-color", c));
  lg.append("rect").attr("width", 160).attr("height", 12).attr("rx", 3).attr("fill", "url(#pg)");
  lg.append("text").attr("class", "lbl").attr("x", 0).attr("y", 32).text("−1");
  lg.append("text").attr("class", "lbl").attr("x", 80).attr("y", 32).attr("text-anchor", "middle").text("0");
  lg.append("text").attr("class", "lbl").attr("x", 160).attr("y", 32).attr("text-anchor", "end").text("+1");
  const bars = svg.append("g").selectAll("path").data(rows).join("path")
    .attr("d", t => hbar(x(0), x(t.count), y(t.topic), y.bandwidth()))
    .attr("fill", t => t.polarity == null ? NEU : polColor(t.polarity));
  hover(bars, t => `<b>Topic ${t.topic}</b><br>${esc(t.name)}<br>${t.count} videos · avg ${fmtPol(t.polarity)}`);
  svg.append("g").selectAll("text").data(rows).join("text").attr("class", "lbl")
    .attr("x", m.l - 12).attr("y", t => y(t.topic) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(t => trunc(t.name, 36));
  svg.append("g").selectAll("text").data(rows).join("text").attr("class", "lbl").attr("fill", INK2)
    .attr("x", t => x(t.count) + 8).attr("y", t => y(t.topic) + y.bandwidth() / 2 + 5)
    .text(t => `${t.count} · ${fmtPol(t.polarity)}`);
  note(svg, "Outlier videos (topic −1) are left out. Topic names are BERTopic's top c-TF-IDF words.");
}


// ---------------------------------------------------------------- mentions sunburst
// Categorical slots 1-4 (blue, orange, aqua, yellow): adjacent pairs pass the
// colorblind check; every ring segment is also labeled, so color isn't alone.
const GROUP_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600"];
function chartSunburst() {
  const { svg } = makeFrame("mentions", "What the videos mention",
    "Click a slice to zoom in, the center to zoom out");
  const data = DATA.mentions;
  if (!data || !data.children || !data.children.length) return empty(svg, "No brands, services, people or categories yet");

  const r = 82, cx = 618, cy = 342;           // ring width; center + 2 rings visible at once
  const root = d3.hierarchy(data).sum(d => d.children ? 0 : (d.value || 0))
    .sort((a, b) => b.value - a.value);
  d3.partition().size([2 * Math.PI, root.height + 1])(root);
  root.each(d => d.current = d);
  const color = d3.scaleOrdinal(data.children.map(c => c.name), GROUP_COLORS);
  const top = d => d.ancestors().find(a => a.depth === 1) || d;
  const avgPol = d => { const v = d.leaves().map(l => l.data.polarity).filter(x => x != null); return v.length ? d3.mean(v) : null; };
  const pathOf = d => d.ancestors().reverse().slice(1).map(a => esc(a.data.name)).join(" › ");

  const arc = d3.arc()
    .startAngle(d => d.x0).endAngle(d => d.x1)
    .padAngle(d => Math.min((d.x1 - d.x0) / 2, 0.006)).padRadius(r * 1.5)
    .innerRadius(d => d.y0 * r).outerRadius(d => Math.max(d.y0 * r, d.y1 * r - 2));
  const arcVisible = d => d.y1 <= 3 && d.y0 >= 1 && d.x1 > d.x0;
  const labelVisible = d => d.y1 <= 3 && d.y0 >= 1 && (d.y1 - d.y0) * (d.x1 - d.x0) > 0.06;
  const labelTransform = d => {
    const x = (d.x0 + d.x1) / 2 * 180 / Math.PI, y = (d.y0 + d.y1) / 2 * r;
    return `rotate(${x - 90}) translate(${y},0) rotate(${x < 180 ? 0 : 180})`;
  };
  const opacity = d => d.depth === 1 ? 0.95 : d.children ? 0.7 : 0.45;

  const g = svg.append("g").attr("transform", `translate(${cx},${cy})`);
  const path = g.append("g").selectAll("path").data(root.descendants().slice(1)).join("path")
    .attr("fill", d => color(top(d).data.name))
    .attr("fill-opacity", d => arcVisible(d.current) ? opacity(d) : 0)
    .attr("pointer-events", d => arcVisible(d.current) ? "auto" : "none")
    .attr("stroke", "#fff").attr("stroke-width", 1)
    .attr("d", d => arc(d.current))
    .style("cursor", d => (d.children || d.data.url) ? "pointer" : "default");
  path.on("mousemove", (ev, d) => {
      const p = avgPol(d);
      showTip(ev, `<b>${pathOf(d)}</b><br>${d.value} ${d.children ? "mentions" : "video"}` +
        (p != null ? `<br>avg. sentiment ${fmtPol(p)}` : "") + (!d.children && d.data.url ? "<br>click to open post" : ""));
    })
    .on("mouseleave", hideTip)
    .on("click", (ev, d) => {
      if (d.children) zoom(d);
      else if (/^https?:\/\//.test(d.data.url)) window.open(d.data.url, "_blank", "noopener");
    });

  const label = g.append("g").attr("pointer-events", "none").attr("text-anchor", "middle")
    .selectAll("text").data(root.descendants().slice(1)).join("text")
    .attr("class", "lbl").attr("dy", "0.35em")
    .attr("fill-opacity", d => +labelVisible(d.current))
    .attr("transform", d => labelTransform(d.current))
    .text(d => trunc(d.data.name, d.depth === 1 ? 14 : 13));

  const center = g.append("circle").attr("r", r - 2).attr("fill", "#fff").attr("pointer-events", "all")
    .style("cursor", "pointer");
  const centerName = g.append("text").attr("text-anchor", "middle").attr("y", -4).style("font-size", "19px").style("font-weight", 400);
  const centerSub = g.append("text").attr("text-anchor", "middle").attr("y", 20).attr("class", "lbl").attr("fill", INK2);

  // legend + breadcrumb on the left
  const lg = svg.append("g").attr("transform", "translate(32,130)");
  root.children.forEach((c, i) => {
    const row = lg.append("g").attr("transform", `translate(0,${i * 30})`).style("cursor", "pointer").on("click", () => zoom(c));
    row.append("rect").attr("width", 14).attr("height", 14).attr("rx", 3).attr("y", -11).attr("fill", color(c.data.name));
    row.append("text").attr("class", "lbl").attr("x", 22).text(`${c.data.name} · ${c.value}`);
  });
  const crumb = svg.append("text").attr("class", "lbl").attr("x", 32).attr("y", 130 + root.children.length * 30 + 24).attr("fill", INK2);

  let focus = root;
  function setCenter(p) {
    centerName.text(trunc(p.depth ? p.data.name : "All mentions", 18));
    centerSub.text(p.depth ? "click to go back" : `${root.value} mentions`);
    crumb.text(p.depth ? "Showing: " + p.ancestors().reverse().slice(1).map(a => a.data.name).join(" › ") : "");
  }
  function zoom(p) {
    focus = p;
    root.each(d => d.target = {
      x0: Math.max(0, Math.min(1, (d.x0 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
      x1: Math.max(0, Math.min(1, (d.x1 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
      y0: Math.max(0, d.y0 - p.depth), y1: Math.max(0, d.y1 - p.depth)
    });
    const t = svg.transition().duration(650);
    path.transition(t)
      .tween("data", d => { const i = d3.interpolate(d.current, d.target); return s => d.current = i(s); })
      .filter(function (d) { return +this.getAttribute("fill-opacity") || arcVisible(d.target); })
      .attr("fill-opacity", d => arcVisible(d.target) ? opacity(d) : 0)
      .attr("pointer-events", d => arcVisible(d.target) ? "auto" : "none")
      .attrTween("d", d => () => arc(d.current));
    label.filter(function (d) { return +this.getAttribute("fill-opacity") || labelVisible(d.target); }).transition(t)
      .attr("fill-opacity", d => +labelVisible(d.target))
      .attrTween("transform", d => () => labelTransform(d.current));
    setCenter(p);
  }
  center.on("click", () => { if (focus.parent) zoom(focus.parent); });
  setCenter(root);
  note(svg, "Each video counts once per name. Zoom into a name to see the videos that mention it.");
}

// ---------------------------------------------------------------- likely sponsored
function chartLikelySponsored() {
  const { svg } = makeFrame("likely-sponsored", "Likely sponsored videos",
    "Videos flagged by each sponsorship signal");
  const sp = DATA.sponsorship;
  if (!sp || !sp.videos) return empty(svg, "No videos yet");
  const d = sp.signals;
  const m = { l: 300, r: 130, t: 118, b: sp.phrases.length ? 130 : 60 };
  const y = d3.scaleBand().domain(d.map(s => s.signal)).range([m.t, bandEnd(d.length, m.t, H - m.b, 52)]).paddingInner(0.32);
  const x = d3.scaleLinear().domain([0, sp.videos]).range([m.l, W - m.r]);
  // light track = all videos, so each bar reads as a share
  svg.append("g").selectAll("rect").data(d).join("rect")
    .attr("x", m.l).attr("y", s => y(s.signal)).attr("width", W - m.r - m.l).attr("height", y.bandwidth())
    .attr("rx", 4).attr("fill", "rgba(0,0,0,0.05)");
  const bars = svg.append("g").selectAll("path").data(d).join("path")
    .attr("d", s => hbar(x(0), x(s.count), y(s.signal), y.bandwidth()))
    .attr("fill", (s, i) => i === 0 ? INK : "rgba(0,0,0,0.45)");
  hover(bars, s => `<b>${esc(s.signal)}</b><br>${s.count} of ${sp.videos} videos (${Math.round(100 * s.count / sp.videos)}%)`);
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl")
    .attr("x", m.l - 14).attr("y", s => y(s.signal) + y.bandwidth() / 2 + 5).attr("text-anchor", "end")
    .style("font-weight", (s, i) => i === 0 ? 400 : 300).text(s => s.signal);
  svg.append("g").selectAll("text").data(d).join("text").attr("class", "lbl")
    .attr("x", W - m.r + 12).attr("y", s => y(s.signal) + y.bandwidth() / 2 + 5)
    .text(s => `${s.count} · ${Math.round(100 * s.count / sp.videos)}%`);
  if (sp.phrases.length) {
    svg.append("text").attr("class", "lbl").attr("x", 32).attr("y", H - 92).style("font-weight", 400).text("Disclosure words found");
    svg.append("text").attr("class", "lbl").attr("x", 32).attr("y", H - 66).attr("fill", INK2)
      .text(trunc(sp.phrases.map(p => `${p.phrase} (${p.count})`).join(" · "), 110));
  }
  note(svg, `Out of ${sp.videos} videos. A video can trip several signals. "Likely" because disclosure words can appear in unpaid posts.`);
}

// ================================================================ across videos
// Everything below draws DATA.insights, from Sonja_insights.py
const INS = DATA.insights || {};
const STATUS = [["Disclosed ad", "#1757ac"], ["Likely ad", "#6aabf1"], ["Unclear", "#dcdcdc"], ["Likely not an ad", "#8c8c8c"]];
const cap1 = s => s ? s[0].toUpperCase() + s.slice(1) : s;
const pct = v => Math.round(100 * v) + "%";
const TOO_FEW = "Needs more videos: this fills in as you add runs";

function legendRow(svg, items, y = 104) {
  let x = 32;
  items.forEach(([name, color]) => {
    svg.append("rect").attr("x", x).attr("y", y - 11).attr("width", 14).attr("height", 14).attr("rx", 3).attr("fill", color);
    svg.append("text").attr("class", "lbl").attr("x", x + 20).attr("y", y + 1).text(name);
    x += 44 + name.length * 7.6;
  });
}
// stacked horizontal bar made of [key, value, color]
function stack(g, parts, x, y, h, tipOf) {
  let at = 0;
  parts.filter(p => p[1] > 0).forEach((p, i, all) => {
    const x0 = x(at) + (i ? 1 : 0), x1 = x(at + p[1]) - (i < all.length - 1 ? 1 : 0);
    const seg = g.append("path").datum(p).attr("fill", p[2])
      .attr("d", i === all.length - 1 ? hbar(x0, x1, y, h) : `M${x0},${y}H${x1}V${y + h}H${x0}Z`);
    hover(seg, tipOf); at += p[1];
  });
}

// ---------------------------------------------------------------- search any word or brand
function chartSearch() {
  const S = INS.search;
  const { svg, fig, cap } = makeFrame("search", "Search any word or brand", "");
  if (!S || !S.videos.length) return empty(svg, "No videos yet");
  const COLORS = ["#1757ac", "#f47230", "#008a6e", "#a8457a"], MAX = 4;
  const plain = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[’‘]/g, "'");
  const bare = s => plain(s).replace(/[^\p{L}\p{N}]/gu, "");
  S.videos.forEach(v => { v._t = plain(v.text); v._c = plain(v.caption); v._b = v.brands.map(bare); });
  const of = S.periods.map((_, i) => S.videos.filter(v => v.period === i).length);

  // whole words only, with simple plurals: "serum" finds "serums" but not "serumize"
  function find(term) {
    const q = plain(term).trim(), key = bare(term);
    const words = q.split(/[\s-]+/).filter(Boolean).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const re = words.length ? new RegExp("(^|[^\\p{L}\\p{N}])(" + words.join("[\\s-]+") + ")(?:'?s|es)?(?![\\p{L}\\p{N}])", "giu") : null;
    const count = s => re ? (s.match(re) || []).length : 0;
    const isBrand = S.videos.some(v => v._b.includes(key));
    const hits = [];
    S.videos.forEach(v => {
      const said = count(v._t), wrote = count(v._c), tagged = key && v._b.includes(key);
      if (!said && !wrote && !tagged) return;
      const view = Object.entries(v.views).find(([b]) => bare(b) === key);
      hits.push({ v, times: said + wrote || 1, feel: isBrand && view ? view[1] : isBrand && Object.keys(v.views).length ? null : v.pol });
    });
    const usesViews = isBrand && hits.some(h => Object.keys(h.v.views).some(b => bare(b) === key));
    const avg = list => { const f = list.map(h => h.feel).filter(x => x != null); return f.length ? { value: d3.mean(f), n: f.length } : null; };
    return { term: term.trim(), re, hits, usesViews, times: d3.sum(hits, h => h.times), people: new Set(hits.map(h => h.v.owner)).size, avg: avg(hits),
      rows: S.periods.map((p, i) => { const list = hits.filter(h => h.v.period === i);
        return { period: p, of: of[i], videos: list.length, times: d3.sum(list, h => h.times), share: of[i] ? list.length / of[i] : 0, feel: avg(list) }; }) };
  }

  // ---- search bar, above the chart
  fig.classed("wide", true);
  const bar = fig.insert("div", "svg").attr("class", "searchbar");
  const form = bar.append("form"), input = form.append("input").attr("type", "text").attr("list", "search-names").attr("aria-label", "Word or brand to search")
    .attr("placeholder", "Type a word, phrase or brand");
  form.append("button").attr("type", "submit").text("Search");
  const names = [...new Map([...S.watch, ...S.common, ...DATA.terms.slice(0, 40).map(t => t.term)].map(n => [bare(n), n])).values()];
  form.append("datalist").attr("id", "search-names").selectAll("option").data(names).join("option").attr("value", d => d);
  const chosen = bar.append("div").attr("class", "chips"), quick = bar.append("div").attr("class", "quick");
  const side = fig.insert("div", "figcaption").attr("class", "quotes");

  const counted = S.watch.map(w => ({ w, n: find(w).hits.length }));
  const picks = counted.filter(d => d.n).sort((a, b) => b.n - a.n).slice(0, 14);
  const silent = counted.length - counted.filter(d => d.n).length;
  const shortcuts = picks.length ? picks : S.common.map(w => ({ w, n: find(w).hits.length }));
  quick.append("span").text(picks.length ? "Watch list: " : "Often mentioned: ");
  quick.selectAll("button").data(shortcuts).join("button").attr("type", "button").text(d => `${d.w} (${d.n})`).on("click", (ev, d) => add(d.w));
  if (picks.length && silent) quick.append("span").text(` ${silent} more on the list never come up.`);

  let terms = [], measure = "videos";
  const MEASURES = [["Videos", "videos", "Videos that mention it"], ["Times said", "times", "Times it was mentioned"], ["Share", "share", "Share of that period's videos"]];
  const ctrl = cap.select(".controls");
  MEASURES.forEach(([lab, k], i) => ctrl.append("button").attr("type", "button").classed("on", i === 0).text(lab).on("click", function () {
    ctrl.selectAll("button").classed("on", false); d3.select(this).classed("on", true); measure = k; draw(); }));
  form.on("submit", ev => { ev.preventDefault(); input.node().value.split(",").forEach(add); input.node().value = ""; });
  function add(t) {
    t = t.trim();
    if (!bare(t) || terms.some(x => bare(x.term) === bare(t))) return;
    const used = terms.map(x => x.color);
    if (terms.length === MAX) { terms.shift(); used.shift(); }
    terms.push({ ...find(t), color: COLORS.find(c => !used.includes(c)) }); draw();
  }

  const g = svg.append("g");
  function draw() {
    chosen.selectAll("*").remove();
    terms.forEach(t => {
      const c = chosen.append("span").attr("class", "chip");
      c.append("i").style("background", t.color);
      c.append("b").text(t.term);
      c.append("span").text(t.hits.length ? ` ${t.hits.length} of ${S.videos.length} videos · said ${t.times}× · ${t.people} creator${t.people === 1 ? "" : "s"} · sentiment ${t.avg ? fmtPol(t.avg.value) : "n/a"}` : " never comes up");
      c.append("button").attr("type", "button").attr("aria-label", `Remove ${t.term}`).text("×").on("click", () => { terms = terms.filter(x => x !== t); draw(); });
    });
    g.selectAll("*").remove(); side.selectAll("*").remove();
    svg.select(".t").text(terms.length ? trunc(terms.map(t => t.term).join(" vs. "), 50) + " over time" : "Search any word or brand");
    const live = terms.filter(t => t.hits.length);
    const say = m => g.append("text").attr("x", W / 2).attr("y", H / 2).attr("text-anchor", "middle").attr("fill", INK3).style("font-size", "18px").text(m);
    if (!live.length) return say(terms.length ? "No video mentions that" : "Type a word above, or pick one from the list");
    quotes(live);
    if (!S.periods.length) return say("These videos have no dates, so there is no timeline");

    const m = { l: 80, r: 40 }, A = [122, 330], B = [404, 530];       // two panels, one shared timeline
    const x = d3.scaleBand().domain(S.periods).range([m.l, W - m.r]).padding(0.25), mid = p => x(p) + x.bandwidth() / 2;
    const top = d3.max(live, t => d3.max(t.rows, r => r[measure])) || 1;
    const y = d3.scaleLinear().domain([0, top]).nice(4).range([A[1], A[0]]), z = d3.scaleLinear().domain([-1, 1]).range([B[1], B[0]]);
    const ax = g.append("g").attr("class", "ax");
    y.ticks(4).filter(v => measure === "share" || Number.isInteger(v)).forEach(v => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(v)).attr("y2", y(v)).attr("stroke", GRID);
      ax.append("text").attr("x", m.l - 12).attr("y", y(v) + 5).attr("text-anchor", "end").text(measure === "share" ? pct(v) : fmtInt(v)); });
    [[-1, "−1"], [0, "0"], [1, "+1"]].forEach(([v, s]) => {
      g.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", z(v)).attr("y2", z(v)).attr("stroke", v ? GRID : "rgba(0,0,0,0.3)");
      ax.append("text").attr("x", m.l - 12).attr("y", z(v) + 5).attr("text-anchor", "end").text(s); });
    S.periods.forEach((p, i) => { ax.append("text").attr("x", mid(p)).attr("y", B[1] + 24).attr("text-anchor", "middle").text(p); });
    g.append("text").attr("class", "lbl").attr("x", m.l).attr("y", A[0] - 14).style("font-weight", 400).text(MEASURES.find(d => d[1] === measure)[2]);
    g.append("text").attr("class", "lbl").attr("x", m.l).attr("y", B[0] - 14).style("font-weight", 400).text("How people feel when they mention it (− negative, + positive)");

    if (live.length === 1) g.append("g").selectAll("path").data(live[0].rows).join("path").attr("fill", live[0].color).attr("d", r => vbar(x(r.period), y(0), y(r[measure]), x.bandwidth()));
    live.forEach(t => {
      const line = (get, ok) => d3.line().defined(ok).x(r => mid(r.period)).y(get)(t.rows);
      if (live.length > 1) {
        g.append("path").attr("d", line(r => y(r[measure]), r => r.of)).attr("fill", "none").attr("stroke", t.color).attr("stroke-width", 2);
        g.append("g").selectAll("circle").data(t.rows.filter(r => r.of)).join("circle").attr("cx", r => mid(r.period)).attr("cy", r => y(r[measure])).attr("r", 4.5).attr("fill", t.color).attr("stroke", "#fff").attr("stroke-width", 1.5);
      }
      g.append("path").attr("d", line(r => z(r.feel.value), r => r.feel)).attr("fill", "none").attr("stroke", t.color).attr("stroke-width", 2);
      g.append("g").selectAll("circle").data(t.rows.filter(r => r.feel)).join("circle").attr("cx", r => mid(r.period)).attr("cy", r => z(r.feel.value)).attr("r", 5)
        .attr("fill", r => r.feel.n < 3 ? "#fff" : t.color).attr("stroke", t.color).attr("stroke-width", 2);
    });
    if (live.length > 1) { let lx = W - m.r; [...live].reverse().forEach(t => {
      const name = trunc(t.term, 18); lx -= name.length * 7.6 + 26;
      g.append("circle").attr("cx", lx).attr("cy", 96).attr("r", 5).attr("fill", t.color); g.append("text").attr("class", "lbl").attr("x", lx + 10).attr("y", 101).text(name); }); }
    const guide = g.append("line").attr("y1", A[0]).attr("y2", B[1]).attr("stroke", "rgba(0,0,0,0.35)").attr("opacity", 0);
    g.append("g").selectAll("rect").data(S.periods.map((p, i) => ({ p, i }))).join("rect").attr("x", d => x(d.p) - x.step() * 0.12).attr("y", A[0] - 6).attr("width", x.step()).attr("height", B[1] - A[0] + 34).attr("fill", "transparent")
      .on("mousemove", (ev, d) => { guide.attr("x1", mid(d.p)).attr("x2", mid(d.p)).attr("opacity", live.length > 1 ? 1 : 0);
        showTip(ev, `<b>${esc(d.p)}</b> · ${of[d.i]} videos` + live.map(t => { const r = t.rows[d.i]; return `<br><b>${esc(t.term)}</b>: ${r.videos} videos (${pct(r.share)}), said ${r.times}×<br>&nbsp;&nbsp;sentiment ${r.feel ? fmtPol(r.feel.value) + ` from ${r.feel.n}` : "n/a"}`; }).join("")); })
      .on("mouseleave", () => { hideTip(); guide.attr("opacity", 0); });
    note2(live.some(t => t.usesViews) ? "For brands: what the speaker thinks of the brand itself. For other words: the whole video's mood. Hollow dots: under 3 videos."
      : "Sentiment is the whole video's mood, not only the sentence with the word. Hollow dots: under 3 videos.");
  }
  function note2(t) { g.append("text").attr("class", "note").attr("x", 32).attr("y", H - 14).text(t); }

  // ---- what people actually said, newest first
  function quotes(live) {
    const head = side.append("p").attr("class", "qh").text("What they said");
    const list = live.flatMap(t => t.hits.map(h => ({ t, h }))).sort((a, b) => (b.h.v.period ?? -1) - (a.h.v.period ?? -1));
    const box = side.append("div").attr("class", "qlist");
    list.slice(0, 40).forEach(({ t, h }) => {
      const q = box.append("p"), v = h.v;
      let src = v.text, hit = null;
      if (t.re) { t.re.lastIndex = 0; hit = t.re.exec(v._t); if (!hit || v._t.length !== v.text.length) { t.re.lastIndex = 0; const c = t.re.exec(v._c); if (!hit && c && v._c.length === v.caption.length) { hit = c; src = v.caption; } else if (v._t.length !== v.text.length) src = v._t; } t.re.lastIndex = 0; }
      q.append("i").style("background", t.color);
      if (hit) { const a = hit.index + hit[1].length, b = a + hit[2].length, s0 = Math.max(0, a - 70), s1 = Math.min(src.length, b + 70);
        q.append("span").text((s0 ? "…" : "") + src.slice(s0, a)); q.append("b").text(src.slice(a, b)); q.append("span").text(src.slice(b, s1) + (s1 < src.length ? "…" : "")); }
      else q.append("span").text("Brand recognized, but the transcript spells it differently: " + trunc(src, 90));
      const who = q.append("span").attr("class", "who").text(` @${v.owner.replace(/^@/, "") || "video"}${v.period != null ? ", " + S.periods[v.period] : ""}`);
      if (/^https?:\/\//.test(v.url)) who.append("a").attr("href", v.url).attr("target", "_blank").attr("rel", "noopener").text(" open");
    });
    if (list.length > 40) head.append("span").attr("class", "who").text(` newest 40 of ${list.length}`);
  }
  const first = shortcuts.length ? shortcuts[0].w : DATA.terms.length ? DATA.terms[0].term : "";
  if (first) add(first); else draw();
}

// ---------------------------------------------------------------- ads over time
function chartAds() {
  const { svg } = makeFrame("ads-time", "Ads and likely ads over time", "Share of videos in each period");
  const a = INS.ads;
  if (!a) return empty(svg, INS.needs || "No videos judged yet");
  const total = d3.sum(a.overall, d => d.count) || 1;
  legendRow(svg, a.overall.map((d, i) => [`${d.status} ${pct(d.count / total)}`, STATUS[i][1]]));
  const d = a.periods.length ? a.periods : [{ period: "All videos", of: total, ...Object.fromEntries(a.overall.map(o => [o.status, o.count])) }];
  const m = { l: 80, r: 40, t: 140, b: 100 };
  const x = d3.scaleBand().domain(d.map(p => p.period)).range([m.l, Math.min(W - m.r, m.l + d.length * 150)]).padding(0.22);
  const y = d3.scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
  const ax = svg.append("g").attr("class", "ax");
  [0, 0.25, 0.5, 0.75, 1].forEach(v => {
    svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(v)).attr("y2", y(v)).attr("stroke", GRID);
    ax.append("text").attr("x", m.l - 12).attr("y", y(v) + 5).attr("text-anchor", "end").text(pct(v));
  });
  d.forEach(p => {
    let at = 0;
    if (p.of) STATUS.forEach(([k, c]) => {
      if (!p[k]) return;
      const y0 = y(at / p.of), y1 = y((at + p[k]) / p.of), whole = at + p[k] === p.of;
      const seg = svg.append("path").datum(p).attr("fill", c).attr("d", vbar(x(p.period), y0, y1 + (whole ? 0 : 2), x.bandwidth(), whole ? 4 : 0));
      hover(seg, () => `<b>${esc(p.period)}</b><br>${k}: ${p[k]} of ${p.of} videos (${pct(p[k] / p.of)})`);
      at += p[k];
    });
    ax.append("text").attr("x", x(p.period) + x.bandwidth() / 2).attr("y", H - m.b + 24).attr("text-anchor", "middle").text(p.period);
    ax.append("text").attr("x", x(p.period) + x.bandwidth() / 2).attr("y", H - m.b + 43).attr("text-anchor", "middle").attr("fill-opacity", 0.7).text(`n=${p.of}`);
  });
  const c = INS.check || {};
  note(svg, (c.auc != null ? `Check: picks a disclosed ad over another video ${pct(c.auc)} of the time (50% is guessing). ` : "Too few disclosed ads to check accuracy yet. ") +
    '"Likely" is a judgment of the wording, not proof of payment.');
}

// ---------------------------------------------------------------- biggest gains and losses
function chartMovers() {
  const { svg } = makeFrame("movers", "Words and phrases with the biggest gains and losses", "Change in the share of videos that say it, newer half vs. older half");
  const d = INS.movers;
  if (!d || (!d.up.length && !d.down.length)) return empty(svg, d ? "No words changed much between the two halves" : TOO_FEW);
  const m = { t: 132, b: 62 }, mid = W / 2, half = 165, rows = Math.max(d.up.length, d.down.length);
  const y = d3.scaleBand().domain(d3.range(rows)).range([m.t, bandEnd(rows, m.t, H - m.b, 48)]).paddingInner(0.28);
  const x = d3.scaleLinear().domain([0, d3.max([...d.up, ...d.down], t => Math.abs(t.change))]).range([0, half]);
  svg.append("text").attr("class", "lbl").attr("x", mid - 20).attr("y", m.t - 16).attr("text-anchor", "end").style("font-weight", 400).text("← Said less");
  svg.append("text").attr("class", "lbl").attr("x", mid + 20).attr("y", m.t - 16).style("font-weight", 400).text("Said more →");
  svg.append("line").attr("x1", mid).attr("x2", mid).attr("y1", m.t - 6).attr("y2", y.range()[1]).attr("stroke", "rgba(0,0,0,0.3)");
  [[d.down, -1], [d.up, 1]].forEach(([list, s]) => list.forEach((t, i) => {
    const end = mid + s * (6 + x(Math.abs(t.change)));
    const bar = svg.append("path").datum(t).attr("d", hbar(mid + s * 6, end, y(i), y.bandwidth())).attr("fill", BAR).attr("fill-opacity", t.clear ? 1 : 0.42);
    hover(bar, () => `<b>${esc(t.term)}</b><br>older half: ${t.was} of ${d.n_older} videos<br>newer half: ${t.now} of ${d.n_newer} videos${t.clear ? "" : "<br>small change, could be chance"}`);
    svg.append("text").attr("class", "lbl").attr("x", end + s * 8).attr("y", y(i) + y.bandwidth() / 2 + 5).attr("text-anchor", s > 0 ? "start" : "end")
      .text(`${trunc(t.term, 21)} ${t.change > 0 ? "+" : "−"}${Math.round(Math.abs(t.change))}`);
  }));
  svg.append("text").attr("class", "note").attr("x", 32).attr("y", H - 38).text(`Older: ${d.older} (${d.n_older} videos). Newer: ${d.newer} (${d.n_newer} videos).`);
  note(svg, "Numbers are percentage points. Dark bars are clearer changes; pale ones could be chance. Needs at least 2 creators.");
}

// ---------------------------------------------------------------- topics over time
function chartHeat() {
  const { svg } = makeFrame("topics-time", "What people talk about over time", "Share of each period's videos that give an opinion on the topic");
  const d = INS.topics && INS.topics.heat;
  if (!d || !d.length) return empty(svg, INS.needs || TOO_FEW);
  const cols = d[0].cells.map(c => c.period), m = { l: 230, r: 32, t: 128, b: 60 };
  const x = d3.scaleBand().domain(cols).range([m.l, W - m.r]).padding(0.04);
  const y = d3.scaleBand().domain(d.map(r => r.topic)).range([m.t, bandEnd(d.length, m.t, H - m.b, 44)]).padding(0.08);
  const top = d3.max(d, r => d3.max(r.cells, c => c.of ? c.videos / c.of : 0)) || 1;
  const shade = d3.scaleLinear().domain([0, 0.001, top]).range(["#f3f3f3", "#cce3fd", "#0f4a96"]);
  cols.forEach(c => svg.append("text").attr("class", "lbl").attr("fill", INK2).attr("x", x(c) + x.bandwidth() / 2).attr("y", m.t - 10).attr("text-anchor", "middle").text(c));
  d.forEach(r => {
    svg.append("text").attr("class", "lbl").attr("x", m.l - 12).attr("y", y(r.topic) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(trunc(cap1(r.topic), 26));
    r.cells.forEach(c => {
      const v = c.of ? c.videos / c.of : 0;
      const cell = svg.append("rect").datum(c).attr("x", x(c.period)).attr("y", y(r.topic)).attr("width", x.bandwidth()).attr("height", y.bandwidth()).attr("rx", 3).attr("fill", shade(v));
      hover(cell, () => `<b>${esc(cap1(r.topic))}</b> · ${esc(c.period)}<br>${c.videos} of ${c.of} videos`);
      if (c.videos) svg.append("text").attr("class", "lbl").attr("x", x(c.period) + x.bandwidth() / 2).attr("y", y(r.topic) + y.bandwidth() / 2 + 5).attr("text-anchor", "middle")
        .style("fill", v / top > 0.45 ? "#fff" : INK).attr("pointer-events", "none").text(pct(v));
    });
  });
  note(svg, "Periods with few videos swing a lot. Hover a cell for the counts.");
}

// ---------------------------------------------------------------- agree or split
function chartAgree() {
  const { svg } = makeFrame("agree", "Where people agree, and where they split", "How creators feel about each topic, most divided at the top");
  const d = INS.topics && [...INS.topics.opinions].sort((a, b) => a.agree - b.agree);
  if (!d || !d.length) return empty(svg, INS.needs || "Needs a topic that at least 4 creators talk about");
  legendRow(svg, [["Negative", NEG], ["Mixed or neutral", NEU], ["Positive", POS]]);
  const m = { l: 230, r: 150, t: 150, b: 60 };
  const y = d3.scaleBand().domain(d.map(t => t.topic)).range([m.t, bandEnd(d.length, m.t, H - m.b, 46)]).paddingInner(0.3);
  svg.append("text").attr("class", "lbl").attr("fill", INK2).attr("x", W - m.r + 12).attr("y", m.t - 12).text("Agreement");
  d.forEach(t => {
    const x = d3.scaleLinear().domain([0, t.people]).range([m.l, W - m.r]);
    stack(svg.append("g"), [["negative", t.negative, NEG], ["mixed or neutral", t.middle, NEU], ["positive", t.positive, POS]], x, y(t.topic), y.bandwidth(),
      p => `<b>${esc(cap1(t.topic))}</b><br>${p[0]}: ${p[1]} of ${t.people} creators`);
    svg.append("text").attr("class", "lbl").attr("x", m.l - 12).attr("y", y(t.topic) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(trunc(cap1(t.topic), 26));
    svg.append("text").attr("class", "lbl").attr("x", W - m.r + 12).attr("y", y(t.topic) + y.bandwidth() / 2 + 5).text(`${pct(t.agree)} · ${t.people} people`);
  });
  note(svg, "Agreement: the chance that two creators picked at random feel the same way. One vote per creator, from their newest video.");
}

// ---------------------------------------------------------------- the same point
function chartSame() {
  const { svg } = makeFrame("same-point", "Are people saying the same thing?", "The most repeated point on each topic, and the share of creators who make it");
  const d = INS.topics && [...INS.topics.shared].sort((a, b) => b.groups[0].people / b.people - a.groups[0].people / a.people).slice(0, 7);
  if (!d || !d.length) return empty(svg, INS.needs || "Needs a topic that at least 4 creators talk about");
  const m = { l: 32, r: 110, t: 112, b: 54 }, step = Math.min(64, (H - m.t - m.b) / d.length);
  d.forEach((t, i) => {
    const y = m.t + i * step, x = d3.scaleLinear().domain([0, t.people]).range([m.l, W - m.r]);
    svg.append("text").attr("class", "lbl").attr("x", m.l).attr("y", y + 12).style("font-weight", 500).text(cap1(t.topic))
      .append("tspan").style("font-weight", 300).attr("fill", INK2).text(t.groups[0].people > 1 ? `   “${trunc(t.groups[0].point, 84 - t.topic.length)}”` : "   everyone makes a different point");
    stack(svg.append("g"), t.groups.map((g, k) => [g, g.people, k === 0 && g.people > 1 ? "#1757ac" : g.people > 1 ? "#84b9f3" : "#dcdcdc"]), x, y + 20, 16,
      p => `“${esc(p[0].point)}”<br>${p[0].people} of ${t.people} creators<br>${esc(p[0].who.join(", "))}${p[0].people > p[0].who.length ? "…" : ""}`);
    svg.append("text").attr("class", "lbl").attr("x", W - m.r + 12).attr("y", y + 33).text(`${t.groups[0].people} of ${t.people}`);
  });
  note(svg, "Dark: the most common point. Light blue: other shared points. Grey: said by one person. Hover to read each one.");
}

// ---------------------------------------------------------------- agreement then and now
function chartShift() {
  const { svg } = makeFrame("agree-shift", "Are opinions coming together or drifting apart?", "Agreement on each topic, older half vs. newer half of the videos");
  const d = INS.topics && INS.topics.shift;
  if (!d || !d.length) return empty(svg, INS.needs || "Needs a topic with 4 or more creators in each half");
  svg.append("circle").attr("cx", 40).attr("cy", 100).attr("r", 6).attr("fill", "#fff").attr("stroke", INK2).attr("stroke-width", 2);
  svg.append("text").attr("class", "lbl").attr("x", 54).attr("y", 105).text("Older half");
  svg.append("circle").attr("cx", 150).attr("cy", 100).attr("r", 6).attr("fill", INK);
  svg.append("text").attr("class", "lbl").attr("x", 164).attr("y", 105).text("Newer half");
  const m = { l: 230, r: 130, t: 140, b: 90 };
  const x = d3.scaleLinear().domain([0, 1]).range([m.l, W - m.r]);
  const y = d3.scalePoint().domain(d.map(t => t.topic)).range([m.t, Math.min(H - m.b, m.t + d.length * 44)]).padding(0.5);
  [0, 0.25, 0.5, 0.75, 1].forEach(v => {
    svg.append("line").attr("x1", x(v)).attr("x2", x(v)).attr("y1", m.t).attr("y2", y.range()[1]).attr("stroke", GRID);
    svg.append("text").attr("class", "lbl").attr("fill", INK2).attr("x", x(v)).attr("y", y.range()[1] + 22).attr("text-anchor", "middle").text(pct(v));
  });
  d.forEach(t => {
    const cy = y(t.topic), g = svg.append("g").datum(t), gap = Math.round(100 * (t.now - t.was));
    g.append("line").attr("x1", x(t.was)).attr("x2", x(t.now)).attr("y1", cy).attr("y2", cy).attr("stroke", INK2).attr("stroke-width", 2);
    g.append("circle").attr("cx", x(t.was)).attr("cy", cy).attr("r", 7).attr("fill", "#fff").attr("stroke", INK2).attr("stroke-width", 2);
    g.append("circle").attr("cx", x(t.now)).attr("cy", cy).attr("r", 7).attr("fill", INK);
    hover(g, () => `<b>${esc(cap1(t.topic))}</b><br>older: ${pct(t.was)} agreement, ${t.n_was} creators<br>newer: ${pct(t.now)} agreement, ${t.n_now} creators`);
    svg.append("text").attr("class", "lbl").attr("x", m.l - 12).attr("y", cy + 5).attr("text-anchor", "end").text(trunc(cap1(t.topic), 26));
    svg.append("text").attr("class", "lbl").attr("x", W - m.r + 14).attr("y", cy + 5).text(gap === 0 ? "no change" : `${gap > 0 ? "+" : "−"}${Math.abs(gap)} points`);
  });
  note(svg, "Moving right means more agreement. With under about 15 creators in a half, small moves are mostly noise.");
}

// ---------------------------------------------------------------- how ads talk
function chartAdWords() {
  const { svg } = makeFrame("ad-words", "How ads talk, and how everyone else talks", "Words that set likely and disclosed ads apart from other videos");
  const w = INS.ad_words || {}, L = (w.others || []).slice(0, 10), R = (w.ads || []).slice(0, 10);
  if (!L.length && !R.length) return empty(svg, INS.needs || "Needs at least 3 ads and 3 other videos");
  const m = { t: 130, b: 50 }, mid = W / 2, rows = Math.max(L.length, R.length);
  const y = d3.scaleBand().domain(d3.range(rows)).range([m.t, bandEnd(rows, m.t, H - m.b, 40)]).paddingInner(0.25);
  const x = d3.scaleLinear().domain([0, d3.max([...L, ...R], d => d.score)]).range([0, 150]);
  svg.append("text").attr("class", "lbl").attr("x", mid - 20).attr("y", m.t - 18).attr("text-anchor", "end").style("font-weight", 400).text("← More in other videos");
  svg.append("text").attr("class", "lbl").attr("x", mid + 20).attr("y", m.t - 18).style("font-weight", 400).text("More in ads →");
  svg.append("line").attr("x1", mid).attr("x2", mid).attr("y1", m.t - 6).attr("y2", y.range()[1]).attr("stroke", "rgba(0,0,0,0.3)");
  [[L, -1, "#8c8c8c"], [R, 1, "#1757ac"]].forEach(([list, s, c]) => list.forEach((d, i) => {
    const end = mid + s * (6 + x(d.score));
    hover(svg.append("path").datum(d).attr("d", hbar(mid + s * 6, end, y(i), y.bandwidth())).attr("fill", c), () => `<b>${esc(d.term)}</b><br>c-TF-IDF ${d.score.toFixed(4)}`);
    svg.append("text").attr("class", "lbl").attr("x", end + s * 8).attr("y", y(i) + y.bandwidth() / 2 + 5).attr("text-anchor", s > 0 ? "start" : "end").text(trunc(d.term, 24));
  }));
  note(svg, "Unclear videos are left out. Terms must appear in at least 2 videos of their group.");
}

// ---------------------------------------------------------------- brands: paid or earned
function chartBrandAds() {
  const { svg } = makeFrame("brand-ads", "Brands: paid attention vs. real talk", "Videos naming each brand, and what people say when it doesn't look like an ad");
  const d = INS.brands || [];
  if (!d.length) return empty(svg, INS.needs || "Needs a brand named in at least 2 videos");
  legendRow(svg, [["In ads and likely ads", "#1757ac"], ["In other videos", "#b4b4b4"]]);
  const m = { l: 200, r: 230, t: 150, b: 50 };
  const y = d3.scaleBand().domain(d.map(b => b.brand)).range([m.t, bandEnd(d.length, m.t, H - m.b, 40)]).paddingInner(0.3);
  const x = d3.scaleLinear().domain([0, d3.max(d, b => b.ads + b.others)]).range([m.l, W - m.r]);
  svg.append("text").attr("class", "lbl").attr("fill", INK2).attr("x", W - m.r + 14).attr("y", m.t - 12).text("Unpaid opinions");
  d.forEach(b => {
    stack(svg.append("g"), [["ads and likely ads", b.ads, "#1757ac"], ["other videos", b.others, "#b4b4b4"]], x, y(b.brand), y.bandwidth(), p => `<b>${esc(b.brand)}</b><br>${p[0]}: ${p[1]} videos`);
    svg.append("text").attr("class", "lbl").attr("x", m.l - 12).attr("y", y(b.brand) + y.bandwidth() / 2 + 5).attr("text-anchor", "end").text(trunc(b.brand, 22));
    svg.append("text").attr("class", "lbl").attr("x", W - m.r + 14).attr("y", y(b.brand) + y.bandwidth() / 2 + 5).text(b.views ? `${b.liked} like · ${b.disliked} dislike` : "none yet");
  });
  note(svg, "Mostly blue may mean paid attention; mostly grey means people bring the brand up on their own.");
}

// ---------------------------------------------------------------- export
const statusEl = document.getElementById("status");
function slug(s) { return s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }

// An SVG drawn as an image can't see the page's web fonts, so the font files
// are fetched once and written into each exported SVG as data URLs.
let FONT_CSS = null;
function blobToDataURL(b) { return new Promise(r => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(b); }); }
async function embeddedFontCSS() {
  if (FONT_CSS !== null) return FONT_CSS;
  try {
    let css = await (await fetch(FONT_URL)).text();
    for (const u of [...new Set([...css.matchAll(/url\((https:[^)]+)\)/g)].map(m => m[1]))]) {
      css = css.split(u).join(await blobToDataURL(await (await fetch(u)).blob()));
    }
    FONT_CSS = css;
  } catch (e) { FONT_CSS = ""; }    // falls back to the next font in FONT
  return FONT_CSS;
}

async function svgToCanvas(svgNode, scale = EXPORT_SCALE) {
  const fontCSS = await embeddedFontCSS();
  return new Promise((resolve, reject) => {
    const clone = svgNode.cloneNode(true);
    clone.setAttribute("width", W); clone.setAttribute("height", H);
    if (fontCSS) { const st = document.createElementNS("http://www.w3.org/2000/svg", "style"); st.textContent = fontCSS; clone.insertBefore(st, clone.firstChild); }
    const src = new XMLSerializer().serializeToString(clone);
    const img = new Image();
    img.onload = () => {
      const c = document.createElement("canvas");
      c.width = W * scale; c.height = H * scale;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      resolve(c);
    };
    img.onerror = reject;
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(src);
  });
}
function canvasBlob(c) { return new Promise(r => c.toBlob(r, "image/png")); }
function save(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
async function downloadOne(id) {
  const ch = CHARTS.find(c => c.id === id);
  save(await canvasBlob(await svgToCanvas(ch.svg)), `${RUN_DATE}_${slug(ch.title)}.png`);
}
async function downloadAll() {
  statusEl.textContent = "Rendering…";
  try {
    if (window.JSZip) {
      const zip = new JSZip();
      for (const [i, ch] of CHARTS.entries()) {
        zip.file(`${String(i + 1).padStart(2, "0")}_${slug(ch.title)}.png`, await canvasBlob(await svgToCanvas(ch.svg)));
      }
      save(await zip.generateAsync({ type: "blob" }), `${RUN_DATE}_sonja_graphs.zip`);
    } else {                      // no JSZip: one file per chart
      for (const ch of CHARTS) await downloadOne(ch.id);
    }
    statusEl.textContent = `${CHARTS.length} graphs at ${W * EXPORT_SCALE}×${H * EXPORT_SCALE} px`;
  } catch (e) { statusEl.textContent = "Export failed: " + e.message; }
}
async function downloadSheet() {
  statusEl.textContent = "Rendering…";
  try {
    const s = 2, cols = 2, pad = 40 * s, head = 110 * s;
    const canv = [];
    for (const ch of CHARTS) canv.push(await svgToCanvas(ch.svg, s));
    const rows = Math.ceil(canv.length / cols);
    const out = document.createElement("canvas");
    out.width = cols * W * s + (cols + 1) * pad;
    out.height = head + rows * H * s + (rows + 1) * pad;
    const ctx = out.getContext("2d");
    await document.fonts.ready;
    ctx.fillStyle = PAGE_BG; ctx.fillRect(0, 0, out.width, out.height);
    ctx.fillStyle = INK; ctx.font = `400 ${36 * s}px ${FONT}`;
    ctx.fillText(document.title, pad, pad + 36 * s);
    ctx.fillStyle = INK2; ctx.font = `300 ${20 * s}px ${FONT}`;
    ctx.fillText(document.getElementById("meta").textContent, pad, pad + 70 * s);
    canv.forEach((c, i) => {
      const x = pad + (i % cols) * (W * s + pad), y = head + pad + Math.floor(i / cols) * (H * s + pad);
      ctx.drawImage(c, x, y);
    });
    save(await canvasBlob(out), `${RUN_DATE}_sonja_all_graphs.png`);
    statusEl.textContent = `Sheet saved, ${out.width}×${out.height} px`;
  } catch (e) { statusEl.textContent = "Export failed: " + e.message; }
}
document.getElementById("dl-all").onclick = downloadAll;
document.getElementById("dl-sheet").onclick = downloadSheet;

// ---------------------------------------------------------------- build
document.getElementById("meta").textContent =
  `${DATA.meta.videos} videos analyzed · ${RUN_DATE}` + (DATA.meta.errors ? ` · ${DATA.meta.errors} error${DATA.meta.errors === 1 ? "" : "s"}` : "");
[chartSearch, chartAds, chartMovers, chartHeat, chartAgree, chartSame, chartShift, chartAdWords, chartBrandAds,
 chartSentiment, chartSunburst, chartTermMap, chartTopTerms, chartPosNeg,
 chartCategories, chartLikelySponsored, chartSponsored, chartEngagement, chartTopics].forEach(fn => {
  try { fn(); } catch (e) { console.error(fn.name, e); }
});
</script>
</body>
</html>
"""


# Frame titles, in order (the app shows these as empty frames before a run)
CHART_TITLES = [
    "Search any word or brand",
    "Ads and likely ads over time",
    "Words and phrases with the biggest gains and losses",
    "What people talk about over time",
    "Where people agree, and where they split",
    "Are people saying the same thing?",
    "Are opinions coming together or drifting apart?",
    "How ads talk, and how everyone else talks",
    "Brands: paid attention vs. real talk",
    "Videos by sentiment",
    "What the videos mention",
    "Terms: how often said vs. average sentiment",
    "Most distinctive words and phrases",
    "Words that set negative and positive videos apart",
    "Sentiment by product category",
    "Likely sponsored videos",
    "Sentiment of sponsored vs. other videos",
    "Likes vs. sentiment",
]


# Free stand-in for Arizona Flare (paid, ABC Dinamo). If Arizona Flare is
# installed on the computer viewing the page, it is used instead.
FONT_URL = ("https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght,SOFT,WONK"
            "@9..144,100..900,0..100,0..1&display=swap")
PAGE_BG = "#e9f0f9"   # pastel blue


def render_dashboard_html(chart_data, title="Sonja — Content Analysis", run_date=None, side=True,
                          bg=PAGE_BG):
    """Return the dashboard as a complete HTML page. side=False hides its own
    text column (for use next to the app's left column); downloads stay on top."""
    run_date = run_date or date.today().isoformat()
    payload = json.dumps(chart_data, default=str).replace("</", "<\\/")
    return (TEMPLATE
            .replace("__DATA__", payload)
            .replace("__TITLE__", title)
            .replace("__DATE__", run_date)
            .replace("__YEAR__", run_date[:4])
            .replace("__BODYCLASS__", "" if side else "no-side")
            .replace("__FONT_URL__", FONT_URL)
            .replace("__BG__", bg))


def show_dashboard(chart_data, height=960, **kwargs):
    """Render the dashboard inside Streamlit. It scrolls inside its own frame,
    so the left column stays put while the charts scroll."""
    import streamlit as st
    html = render_dashboard_html(chart_data, **kwargs)
    if hasattr(st, "iframe"):          # Streamlit 1.5x and newer
        st.iframe(html, height=height)
    else:                              # older Streamlit
        import streamlit.components.v1 as components
        components.html(html, height=height, scrolling=True)