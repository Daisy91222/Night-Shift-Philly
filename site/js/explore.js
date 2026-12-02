// Explore page: the baseline service map and every service scenario, with an impact and equity panel.
// Reads data/web/ once on load; switching scenario or end only restyles the map and redraws the panel.
import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6/+esm";
import { COLORS, RAMPS, addLayers, createMap, divergingFill, loadData, scaleMax, seqFill, showGroups, styleRoutes } from "./map-core.js";
import { DESCRIBE, GROUPS, MEASURES, SHORTCUTS } from "./views.js";

const LAYERS = { tracts: "Census tracts", routes: "Night routes", stops: "Night stops" };
const END_NAME = { home: "where commuters live", work: "where they work" };
const SOURCE = "Data: SEPTA GTFS (weekday 18 Nov 2026, 00:00–05:00), ACS & PUMS 2020–24, LODES 2024, OpenStreetMap. "
  + "Scenarios and equity models: notebooks 06–06c.";

// ---------- helpers ----------
const $ = (sel) => document.querySelector(sel);
const fx = (x, d = 1) => (Math.abs(x) < 0.5 * 10 ** -d ? 0 : x).toFixed(d);
const signed = (x, d = 1) => { const s = fx(x, d); return +s > 0 ? `+${s}` : +s < 0 ? `−${s.slice(1)}` : s; };
const stat = (k, v, cls = "") => `<div class="stat ${cls}"><span class="v">${v}</span><span class="k">${k}</span></div>`;
const swatch = (color, label, kind = "box") => `<div class="sw"><i class="${kind}" style="--c:${color}"></i>${label}</div>`;
const ramp = (stops, labels) => `<div class="ramp" style="--a:${stops[0]};--b:${stops[1]};--c:${stops[2]}"></div>
  <div class="ramp-l">${labels.map((l) => `<span>${l}</span>`).join("")}</div>`;
const tone = (x) => (x <= -0.005 ? "faster" : x >= 0.005 ? "slower" : "");

// ---------- page skeleton ----------
const root = $("#explore");
root.innerHTML = `
  <details id="panel"><summary>Scenarios</summary><div class="pin">
    <div class="seg" id="end"><button data-end="home">Home end</button><button data-end="work">Work end</button></div>
    <div id="list"></div>
    <h6>Layers</h6><div id="layers"></div>
    <p id="source">${SOURCE}</p>
    <div id="tourbox"><h6>Shortcuts</h6><div id="tour"></div></div>
  </div></details>
  <div id="stage"><div id="map"></div><div id="impact">Loading map data…</div><div id="legend"></div></div>`;
if (window.innerWidth > 900) $("#panel").open = true;
const fit = () => { root.style.height = innerWidth > 900 ? `${innerHeight - root.getBoundingClientRect().top - scrollY}px` : ""; };
fit();
addEventListener("resize", () => { fit(); map?.resize(); });

const state = { s: "baseline", end: "home", off: new Set(["stops"]), open: null };  // open: the expanded scenario group
let data, map, scen, orRows;

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  state.s = GROUPS.some((g) => g.ids.includes(h.get("s"))) ? h.get("s") : "baseline";
  state.end = h.get("end") === "work" ? "work" : "home";
  state.open = GROUPS.find((g) => g.ids.length > 1 && g.ids.includes(state.s))?.name ?? state.open;
  const cam = (h.get("cam") || "").split("/").map(Number);
  return cam.length === 3 && cam.every(Number.isFinite) ? { zoom: cam[0], center: [cam[2], cam[1]] } : null;
}
function writeHash() {
  const c = map.getCenter();
  history.replaceState(null, "", `#s=${state.s}&end=${state.end}&cam=${map.getZoom().toFixed(1)}/${c.lat.toFixed(4)}/${c.lng.toFixed(4)}`);
}
const label = (id) => (id === "baseline" ? "Baseline" : scen[id].label + (id === "headway_half" ? " (reference)" : ""));

// ---------- controls ----------
function renderControls() {
  // four group buttons; a group's scenarios show only while it is open (Baseline has none and selects at once)
  $("#list").innerHTML = GROUPS.map((g) => {
    const single = g.ids.length === 1, active = g.ids.includes(state.s), open = !single && state.open === g.name;
    return `<button class="grp ${active ? "active" : ""} ${open ? "open" : ""}" data-g="${g.name}">${g.name}${single ? "" : `<span class="chev">›</span>`}</button>`
      + (open ? `<div class="subs">${g.ids.map((id) => `<button data-s="${id}" class="${id === state.s ? "on" : ""}" title="${DESCRIBE[id]}">${label(id)}</button>`).join("")}</div>` : "");
  }).join("");
  for (const b of $("#end").children) b.classList.toggle("on", b.dataset.end === state.end);
  $("#layers").innerHTML = Object.entries(LAYERS).map(([g, n]) =>
    `<label><input type="checkbox" data-g="${g}" ${state.off.has(g) ? "" : "checked"}> ${n}</label>`).join("");
  $("#tour").innerHTML = SHORTCUTS.map((id, i) =>
    `<a href="#s=${id}&end=home" title="${label(id)}" class="${id === state.s ? "on" : ""}">${"①②③④⑤"[i]}</a>`).join("");
}
$("#list").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.s) { state.s = b.dataset.s; return update(); }
  const g = GROUPS.find((x) => x.name === b.dataset.g);
  if (g.ids.length === 1) { state.s = g.ids[0]; state.open = null; return update(); }
  state.open = state.open === g.name ? null : g.name; renderControls();
});
$("#end").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.end = b.dataset.end; update(); } });
$("#layers").addEventListener("change", (e) => {
  const g = e.target.dataset.g; e.target.checked ? state.off.delete(g) : state.off.add(g); update();
});

// ---------- map ----------
let max = 1;
function applyMap() {
  const id = state.s, end = state.end;
  showGroups(map, new Set(Object.keys(LAYERS).filter((g) => !state.off.has(g))));
  if (id === "baseline") {
    map.setPaintProperty("tracts-fill", "fill-color", seqFill(`base_${end}`, RAMPS.access));
    styleRoutes(map, null);
  } else {
    max = scaleMax(data.tracts.features, `d_${id}_${end}`);
    map.setPaintProperty("tracts-fill", "fill-color", divergingFill(`d_${id}_${end}`, max));
    styleRoutes(map, id);
  }
}

function renderLegend() {
  const r = RAMPS.access;
  $("#legend").innerHTML = state.s === "baseline"
    ? `<h6>Walk + wait (min)</h6>` + ramp(r.map((s) => s[1]), ["15", "30", "45+"])
      + `<div class="sws">${swatch(COLORS.owl, "B1 / L1 OWL", "line thick") + swatch(COLORS.night, "Other night routes", "line")}</div>`
    : `<h6>Change in walk + wait (min)</h6>` + ramp([COLORS.faster, COLORS.neutral, COLORS.slower], [`−${max} faster`, "0", `+${max} slower`])
      + `<div class="sws">${swatch(COLORS.faster, "More frequent", "line thick") + swatch(COLORS.dropped, "Removed", "line dash")
      + swatch(COLORS.night, "Other routes", "line faint")}</div>`;
}

// ---------- impact & equity panel ----------
const qOf = (cf) => data.equity.quartiles.find((q) => cf <= q.car_free_max)?.q ?? 4;

function equityRows(id) {
  if (id !== "baseline") return data.equity.rows.filter((d) => d.scenario === id);
  // baseline: commuter-weighted mean access time by car-free quartile (home end), tracts with a night stop
  const acc = {};
  for (const { properties: p } of data.tracts.features) {
    if (typeof p.base_home !== "number" || typeof p.carfree_share !== "number") continue;
    const a = (acc[qOf(p.carfree_share)] ??= { w: 0, s: 0 }); a.w += p.night; a.s += p.night * p.base_home;
  }
  return [1, 2, 3, 4].map((q) => ({ q, base: acc[q].s / acc[q].w }));
}

function equityChart(id) {
  const r = scen[id], rows = equityRows(id);
  const [key, unit, title, color] = id === "baseline" ? ["base", " min", "Walk + wait (min)", COLORS.muted]
    : id === "headway_x2" ? ["mean_d_min", " min", "Minutes added", COLORS.slower]
    : r.group === "decrease" ? ["affected_pct", "%", "Share of commuters affected", COLORS.slower]
    : ["better_pct", "%", "Share saving 10+ min", COLORS.faster];
  const chart = Plot.plot({
    width: 290, height: 150, marginTop: 18, marginBottom: 38, marginLeft: 4, marginRight: 4,
    style: { background: "transparent", color: COLORS.muted, fontSize: "11px" },
    x: { domain: [1, 2, 3, 4], tickFormat: (q) => (q === 1 ? "Q1 fewest" : q === 4 ? "Q4 most" : `Q${q}`), label: "Share of car-free commuters →",
      labelAnchor: "center", labelOffset: 32, tickSize: 0 },
    y: { axis: null, domain: [0, Math.max(1, ...rows.map((d) => d[key]))] },
    marks: [Plot.barY(rows, { x: "q", y: key, fill: color }), Plot.ruleY([0], { stroke: COLORS.muted }),
      Plot.text(rows, { x: "q", y: key, text: (d) => fx(d[key]) + unit, dy: -8, fill: COLORS.text })],
  });
  const el = document.createElement("div");
  el.innerHTML = `<h6>${title}</h6>`;
  el.append(chart);
  return el;
}

function orTable(id) {
  const rows = orRows.filter((d) => d.scenario === id && d.quartile === "4");
  if (!rows.length) return "";
  const wls = rows[0].method.startsWith("difference");
  const sig = (d) => (wls ? d.ci_low > 0 || d.ci_high < 0 : d.ci_low > 1 || d.ci_high < 1);
  const est = (v) => (wls ? signed(v, 1) : v >= 100 ? fx(v, 0) : fx(v, 2));
  return `<h6>Q4 vs Q1 · ${wls ? "minutes added" : "odds ratio"}</h6>
    <table class="or"><tr><th></th><th>Q4 vs Q1</th><th>95% CI</th></tr>${
    Object.entries(MEASURES).map(([v, name]) => { const d = rows.find((x) => x.variable === v); return d
      ? `<tr class="${sig(d) ? "sig" : ""}"><td>${name}</td><td>${est(+d.estimate)}</td><td>${est(+d.ci_low)} – ${est(+d.ci_high)}</td></tr>` : ""; }).join("")
    }</table><p class="cap">Bold: significant at 95%.</p>`;
}

function renderImpact() {
  const id = state.s, e = state.end, box = $("#impact");
  if (id === "baseline") {
    box.innerHTML = `<h4>Baseline</h4><div class="stats">${stat(`walk + wait (median, ${e})`, `${fx(data.baseline[e].median_access_min)} min`, "hi")}</div>`;
  } else {
    const r = scen[id];
    box.innerHTML = `<h4>${label(id)}</h4><div class="stats">
      ${stat("night trips", `${signed(r.trips_pct)}%`)}
      ${stat(`walk + wait per commuter (${e})`, `${signed(r[`d_${e}`], 2)} min`, tone(r[`d_${e}`]))}</div>`;
  }
  box.append(equityChart(id));
  if (id !== "baseline") box.insertAdjacentHTML("beforeend", orTable(id));
}

// ---------- detail cards ----------
const popup = new maplibregl.Popup({ maxWidth: "300px", className: "card" });
const row = (k, v) => `<tr><th>${k}</th><td>${v}</td></tr>`;
const yes = (b) => (b ? "yes" : "no");
function showCard(ev) {
  const pick = (l) => map.queryRenderedFeatures(ev.point, { layers: l.filter((x) => map.getLayer(x)) })[0];
  const f = pick(["stops"]) || pick(["tracts-fill"]);
  if (!f) return popup.remove();
  const p = f.properties, id = state.s, end = state.end, el = document.createElement("div");
  if (f.layer.id === "stops") {
    const sc = id !== "baseline" ? id : null;
    el.innerHTML = `<h6>${p.name}</h6><table>${row("Night routes", p.routes)}${row("Best headway", `${fx(p.best_headway, 0)} min`)}
      ${row("Poorly lit stop", p.poorly_lit == null ? "not rated" : yes(p.poorly_lit))}
      ${row("Commuters choosing it (home)", sc ? `${fx(p.users_home, 0)} → ${fx(p[`u_${sc}_home`] ?? 0, 0)}` : fx(p.users_home, 0))}
      ${row("Commuters choosing it (work)", fx(p.users_work, 0))}</table>` + (sc ? `<p class="cap">Home end, baseline → ${label(sc)}.</p>` : "");
  } else {
    el.innerHTML = `<h6>Tract ${p.geoid}</h6><table>${row("Night-shift commuters living here", fx(p.night, 0))}
      ${row("Commuters without a car", `${fx(100 * p.carfree_share, 0)}%`)}
      ${row(`Mean walk + wait (${end})`, typeof p[`base_${end}`] === "number" ? `${fx(p[`base_${end}`])} min` : "no night stop")}</table>`;
    const group = GROUPS.find((g) => g.ids.includes(id));
    const ids = (id === "baseline" ? GROUPS.slice(1).flatMap((g) => g.ids) : group.ids).filter((s) => typeof p[`d_${s}_${end}`] === "number");
    if (ids.length) {
      const rows = ids.map((s) => ({ label: label(s), v: p[`d_${s}_${end}`], on: s === id }));
      el.append(Plot.plot({
        width: 270, height: 17 * rows.length + 40, marginLeft: 130, marginRight: 40, insetLeft: 30,
        style: { background: "transparent", color: COLORS.muted, fontSize: "10px" },
        x: { label: `Δ walk + wait, ${end} end (min)`, grid: true }, y: { label: null, domain: rows.map((r) => r.label) },
        marks: [Plot.barX(rows, { x: "v", y: "label", fill: (r) => (r.v < 0 ? COLORS.faster : COLORS.slower), fillOpacity: (r) => (r.on || id === "baseline" ? 1 : 0.45) }),
          Plot.ruleX([0], { stroke: COLORS.muted }),
          Plot.text(rows, { x: "v", y: "label", text: (r) => signed(r.v, 1), dx: 4, textAnchor: "start", fill: COLORS.text })],
      }));
    }
  }
  popup.setLngLat(ev.lngLat).setDOMContent(el).addTo(map);
}

function update() {
  popup.remove();
  renderControls(); applyMap(); renderLegend(); renderImpact(); writeHash();
}

// ---------- boot ----------
const cam = readHash();
map = createMap("map", cam || {});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-left");
const csv = (t) => { const [h, ...ls] = t.trim().split("\n").map((l) => l.split(",")); return ls.map((l) => Object.fromEntries(h.map((k, i) => [k, l[i]]))); };
const [d, orText] = await Promise.all([
  loadData(["tracts.geojson", "routes.geojson", "stops.geojson", "coverage.json", "baseline.json", "scenarios.json", "equity.json"]),
  fetch(new URL("../../data/web/or_table.csv", import.meta.url)).then((r) => r.text()),
  new Promise((r) => map.once("load", r)),
]);
data = d; orRows = csv(orText);
scen = Object.fromEntries(data.scenarios.map((r) => [r.id, r]));
addLayers(map, { ...data, catchments: { type: "FeatureCollection", features: [] }, blocks: { type: "FeatureCollection", features: [] } });
map.on("moveend", writeHash);
map.on("click", showCard);
for (const l of ["stops", "tracts-fill"]) {
  map.on("mouseenter", l, () => { map.getCanvas().style.cursor = "pointer"; });
  map.on("mouseleave", l, () => { map.getCanvas().style.cursor = ""; });
}
addEventListener("hashchange", () => { const c = readHash(); update(); if (c) map.jumpTo(c); });
update();
