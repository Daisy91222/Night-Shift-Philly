// Story page (site/PLAN.md §6): Scrollama steps -> map state. Every number in the text is filled from data/web/ via [data-k].
import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6/+esm";
import { COLORS, GROUPS, HOME, RAMPS, loadData, createMap, addLayers, divergingFill, scaleMax, seqFill, showGroups, styleRoutes } from "./map-core.js";

const d = await loadData(["tracts.geojson", "routes.geojson", "stops.geojson", "catchments.geojson", "coverage.json",
  "baseline.json", "scenarios.json", "profile.json", "equity.json"]);
const S = Object.fromEntries(d.scenarios.map((s) => [s.id, s]));
const P = (v, c) => d.profile.profile.find((r) => r.variable === v && r.category === c);
const eq = (s, q) => d.equity.rows.find((r) => r.scenario === s && r.q === q);
const n0 = (x) => Math.round(x).toLocaleString("en-US"), n1 = (x) => Math.abs(x).toFixed(1), pct = (x) => (100 * x).toFixed(0);
const od = d.baseline.od_pct;
const d3sum = (fs) => fs.reduce((a, f) => a + (f.properties.night || 0), 0);  // night-shift commuters living in these tracts

// ---- numbers in the text ---------------------------------------------------------------------------------------
const K = {
  biv_n: n0(d.tracts.features.filter((f) => f.properties.bivar_class === "3-3").length),
  biv_share: n0(100 * d3sum(d.tracts.features.filter((f) => f.properties.bivar_class === "3-3")) / d3sum(d.tracts.features)),
  n_night_k: n0(Math.round(P("size", "weighted commuters").night / 1000) * 1000),
  n_night: n0(Math.round(P("size", "weighted commuters").night / 100) * 100),
  night_share: n1(100 * d.profile.params.night_share.est),
  inc_night: "$" + n0(Math.round(P("income", "median household income").night / 100) * 100),
  inc_day: "$" + n0(Math.round(P("income", "median household income").day / 100) * 100),
  black_night: pct(P("race", "NH Black").night), black_day: pct(P("race", "NH Black").day),
  tw_night: pct(P("industry_group", "Transportation & warehousing").night), tw_day: pct(P("industry_group", "Transportation & warehousing").day),
  af_night: pct(P("industry_group", "Accommodation & food services").night), af_day: pct(P("industry_group", "Accommodation & food services").day),
  cf_night: pct(P("vehicles", "none").night), cf_day: pct(P("vehicles", "none").day),
  cov_day: n1(d.coverage.home.day), cov_night: n1(d.coverage.home.night), cov_owl: n1(d.coverage.home.owl),
  cov_owl_work: n1(d.coverage.work.owl), owl_stops: n0(d.coverage.stops.owl), night_stops: n0(d.coverage.stops.night),
  med_access: n1(d.baseline.home.median_access_min), delay_share: n0(d.baseline.home.delay_share_pct),
  med_walk: n0(d.baseline.home.median_walk_m), exp_home: n1(d.baseline.home.exposed_pct), exp_work: n1(d.baseline.work.exposed_pct),
  priority: n0(d.baseline.priority_blocks),
  od_direct: n1(od.A + od.B), od_transfer: n1(od.C), od_none: n1(od.D), od_nostop: n1(od.E),
  b1_aff: n1(S.no_b1_owl.affected_home), b1_q4: n1(eq("no_b1_owl", 4).affected_pct), b1_q1: n1(eq("no_b1_owl", 1).affected_pct),
  b1_trips: n0(-S.no_b1_owl.trips_pct), trim_trips: n0(-S.trim_greedy10.trips_pct), trim_d: Math.abs(S.trim_greedy10.d_home).toFixed(2),
  re_d: n1(S.realloc10.d_home), re_trips: (S.realloc10.trips_pct < 0 ? "−" : "+") + n1(S.realloc10.trips_pct), tiers_d: n1(S.improve_tiers.d_home), tiers_trips: n0(S.improve_tiers.trips_pct),
};
for (const el of document.querySelectorAll("[data-k]")) el.textContent = K[el.dataset.k] ?? "?";

// ---- profile chart (steps "profile" and "measured") -------------------------------------------------------------
const rows = [["Transportation & warehousing", "industry_group", "Transportation & warehousing"],
  ["Accommodation & food", "industry_group", "Accommodation & food services"], ["Education", "industry_group", "Educational services"],
  ["Non-Hispanic Black", "race", "NH Black"], ["Non-Hispanic white", "race", "NH White"], ["Aged 16–24", "age", "16-24"],
  ["Below poverty", "poverty", "below"], ["No vehicle", "vehicles", "none"], ["Ride the bus", "mode", "bus"]]
  .flatMap(([label, v, c]) => [{ label, who: "Night shift", v: 100 * P(v, c).night }, { label, who: "Day", v: 100 * P(v, c).day }]);
document.getElementById("chart").append(Plot.plot({
  title: `Night-shift commuters earn ${K.inc_night} vs ${K.inc_day} and work in different industries`,
  // grouped bars: night shift and day side by side within each category
  width: 560, height: 500, marginLeft: 190, marginRight: 40, marginBottom: 10, style: { background: "transparent", color: COLORS.text, fontSize: "12px" },
  x: { axis: null }, y: { axis: null, domain: ["Night shift", "Day"] },  // every bar carries its value, so no x axis
  fy: { label: null, axis: "left", domain: [...new Set(rows.map((r) => r.label))], padding: 0.2 },
  color: { domain: ["Night shift", "Day"], range: [COLORS.night, COLORS.muted], legend: true },
  // day marks carry class "day": dimmed by default, highlighted while the pointer is on a day bar or the "Day" legend (story.css)
  marks: ["Night shift", "Day"].flatMap((who) => {
    const data = rows.filter((r) => r.who === who), className = who === "Day" ? "day" : "night";
    return [Plot.barX(data, { x: "v", y: "who", fy: "label", fill: "who", className }),
      Plot.text(data, { x: "v", y: "who", fy: "label", text: (r) => r.v.toFixed(0) + "%", textAnchor: "start", dx: 4,
        fill: COLORS.text, fontSize: 11, className })];
  }),
}), Object.assign(document.createElement("p"), { className: "story-source",
  textContent: "Source: ACS PUMS 2020–2024, Philadelphia residents who commute (data/web/profile.json)." }));

// ---- map states -----------------------------------------------------------------------------------------------------
const map = createMap("map", { interactive: false });
const legend = document.getElementById("legend");
const ramp = (stops, label) => `<div class="ramp-label">${label}</div><div class="ramp" style="background:linear-gradient(90deg,${stops.map((s) => s[1]).join(",")})"></div>
  <div class="ramp-ticks">${stops.map((s) => `<span>${s[0]}</span>`).join("")}</div>`;
const sw = (c, t, line) => `<div class="sw"><i style="background:${c};${line ? "height:3px" : ""}"></i>${t}</div>`;
const fill = (expr) => map.setPaintProperty("tracts-fill", "fill-color", expr);
// 3 × 3 bivariate matrix, key "density-carfree" tertiles (as bivar_class in notebook 02). Only the overlap is highlighted:
// top right darkest, top-middle and middle-right second, centre light; every other class light gray
const GRAY = "rgba(184, 188, 196, 0.35)";  // light gray, mostly transparent so the blue overlap stands out
const BIV = { "1-1": GRAY, "2-1": GRAY, "3-1": GRAY, "1-2": GRAY, "2-2": "#c6dcf6", "3-2": "#6fa6ec", "1-3": GRAY, "2-3": "#6fa6ec",
  "3-3": "#1544c8" };
const BIVAR = ["match", ["get", "bivar_class"], ...Object.entries(BIV).flat(), "rgba(0,0,0,0)"];
// single-variable versions of the same map: one tertile (first or second digit of bivar_class), same blues
const ONE = { 3: BIV["3-3"], 2: BIV["3-2"], 1: GRAY };
const oneFill = (start) => ["match", ["slice", ["get", "bivar_class"], start, start + 1], "3", ONE[3], "2", ONE[2], "1", ONE[1], "rgba(0,0,0,0)"];
const oneLegend = (name) => `<div class="ramp-label">${name}, tract tertiles</div><div class="one">${
  [1, 2, 3].map((k) => `<span><i style="background:${ONE[k]}"></i>${["Bottom", "Middle", "Top"][k - 1]} third</span>`).join("")}</div>`;
const BIV_MODES = {
  both: () => [BIVAR, bivarLegend()],
  night: () => [oneFill(0), oneLegend("Night-shift density")],
  carfree: () => [oneFill(2), oneLegend("Car-free share")],
};
let bivMode = "both";
function bivApply() {
  const [expr, html] = BIV_MODES[bivMode]();
  fill(expr);
  for (const b of document.querySelectorAll("#bivtoggle button")) b.classList.toggle("on", b.dataset.m === bivMode);
  return html;
}
document.getElementById("bivtoggle").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b || !map.getLayer("tracts-fill")) return;
  bivMode = b.dataset.m; legend.innerHTML = bivApply();
});
const bivarLegend = () => `<div class="biv"><div class="biv-y">Car-free share →</div><div class="biv-grid">${
  [3, 2, 1].map((c) => [1, 2, 3].map((d) => `<i style="background:${BIV[`${d}-${c}`]}"></i>`).join("")).join("")
}</div><div class="biv-x">Night-shift density →</div></div>`;
const ACCESS = RAMPS.access, CONNECT = RAMPS.connect, interp = seqFill;
let blocksLoaded = false;

function catchment(kind) {
  map.setFilter("catch-main", ["==", ["get", "kind"], kind]);
  map.setPaintProperty("catch-main", "fill-color", kind === "owl" ? COLORS.owl : COLORS.night);
  map.setFilter("stops", kind === "owl" ? ["get", "is_owl"] : null);
  map.setFilter("routes-line", kind === "owl" ? ["get", "is_owl"] : null);
}
function scenario(id) {
  const prop = `d_${id}_home`, max = scaleMax(d.tracts.features, prop);
  fill(divergingFill(prop, max));
  styleRoutes(map, id);
  return ramp([[`−${max}`, COLORS.faster], ["0", COLORS.neutral], [`+${max}`, COLORS.slower]], "Change in access time, home end (minutes)")
    + sw(COLORS.dropped, "Route removed", true) + (id === "realloc10" ? sw(COLORS.faster, "Route upgraded", true) : "");
}

const STEPS = {
  open: () => (show(["routes"]), map.setPaintProperty("routes-line", "line-width", ["case", ["get", "is_owl"], 4, 1.2]),
    sw(COLORS.owl, "B1 OWL and L1 OWL", true) + sw(COLORS.night, "Other night routes running in 2026", true)),
  profile: () => null, measured: () => null,
  bivar: () => (show(["tracts"]), bivApply()),
  owl: () => (show(["catchments", "routes", "stops"]), catchment("night"),
    sw(COLORS.owl, "Within 800 m of a B1 / L1 OWL stop (left)") + sw(COLORS.night, "Within 800 m of any night stop (right)")
    + sw(COLORS.day, "Within 800 m of a daytime stop (reference)")),
  night: () => (show(["catchments", "routes", "stops"]), catchment("night"),
    sw(COLORS.night, "Within 800 m of any night stop") + sw(COLORS.day, "Within 800 m of a daytime stop (reference)")),
  wait: () => (show(["tracts"]), fill(interp("base_home", ACCESS)),
    ramp(ACCESS.map(([v, c]) => [v === 45 ? "45+" : v, c]), "Mean access time, home end (minutes)")),
  walk: () => {
    if (!blocksLoaded) { blocksLoaded = true; loadData(["blocks.geojson"]).then((b) => map.getSource("blocks").setData(b.blocks)); }
    show(["blocks", "stops"]);
    setFlowWidth(map, "total");
    return sw(COLORS.lit, "Lit block (width = night walkers)", true) + sw(COLORS.poorlyLit, "Poorly lit block", true)
      + sw(COLORS.priority, "Priority block: busy and poorly lit", true);
  },
  transfer: () => (show(["tracts"]), fill(interp("connected_pct", CONNECT)),
    ramp(CONNECT.map(([v, c]) => [v + "%", c]), "Night trips to work reachable directly or with one transfer")),
  cut: () => (show(["tracts", "routes"]), scenario("no_b1_owl")),
  realloc: () => (show(["tracts", "routes"]), scenario("realloc10")),
  end: () => (show(["routes"]), ""),
};
// blocks start empty and load only when the walking step is reached (7.6 MB)
let pending = "open";
const CAMERA = { walk: { center: [-75.172, 39.898], zoom: 13.6 } };

// ---- cross-fade: every layer stays "visible"; steps fade opacity out, restyle while invisible, then fade back in ----
const FADE_OUT = 300, FADE_IN = 500;  // 0.8 s per step change
const OPACITY = { fill: ["fill-opacity"], line: ["line-opacity"], circle: ["circle-opacity", "circle-stroke-opacity"] };
const base = {};  // full opacity of each layer as defined in map-core.js
let shown = new Set(), timer;
const show = (groups) => { shown = new Set(groups); };
const props = (id) => OPACITY[map.getLayer(id).type];
function setOpacity(id, v, ms) {
  for (const p of props(id)) {
    map.setPaintProperty(id, `${p}-transition`, { duration: ms, delay: 0 });
    map.setPaintProperty(id, p, v === null ? base[id][p] : v);
  }
}
function initFade() {
  map.setLayoutProperty("routes-line", "line-sort-key", ["case", ["get", "is_owl"], 1, 0]);  // OWL lines on top
  for (const id of Object.values(GROUPS).flat()) {
    base[id] = Object.fromEntries(props(id).map((p) => [p, map.getPaintProperty(id, p) ?? 1]));
    setOpacity(id, 0, 0);
    map.setLayoutProperty(id, "visibility", "visible");
  }
}

function apply(step) {
  styleRoutes(map, null); map.setFilter("stops", null); map.setFilter("routes-line", null);
  map.setPaintProperty("routes-line", "line-width", 1.6);  // default from map-core.js; the opening step widens the OWL lines
  shown = new Set();
  const html = STEPS[step]?.();
  const routeOpacity = map.getPaintProperty("routes-line", "line-opacity");  // styleRoutes dims routes under a scenario
  for (const [g, ids] of Object.entries(GROUPS))
    for (const id of ids) {
      setOpacity(id, shown.has(g) ? null : 0, FADE_IN);
      if (id === "routes-line" && shown.has(g)) map.setPaintProperty(id, "line-opacity", routeOpacity);
    }
  const chart = html === null;
  overlay(step);
  if (!chart && html) legend.innerHTML = html;
  legend.classList.toggle("off", chart || !html);
}

// ---- swipe comparison (step 3): a second map, clipped to the left of the handle, synced with the main map ----
// left side = map2, right side = the main map as set by the step itself
const EMPTY = { type: "FeatureCollection", features: [] };
let map2, map2Ready;
const setFlowWidth = (m, prop) => {
  const w = (add) => ["interpolate", ["linear"], ["get", prop], 0, 0.6 + add, 2, 1.2 + add, 10, 2.4 + add, 50, 5 + add, 250, 9 + add];
  m.setPaintProperty("blocks-line", "line-width", w(0)); m.setPaintProperty("blocks-priority", "line-width", w(4));
};
const SWIPE = {
  owl: { tags: ["OWL lines only", "All night routes"], colors: [COLORS.owl, COLORS.night], left: (m) => {
    showGroups(m, new Set(["catchments", "routes", "stops"]));
    m.setFilter("catch-main", ["==", ["get", "kind"], "owl"]); m.setPaintProperty("catch-main", "fill-color", COLORS.owl);
    m.setFilter("stops", ["get", "is_owl"]); m.setFilter("routes-line", ["get", "is_owl"]);
  } },
};
function ensureSwipe() {
  if (map2) return map2Ready;
  map2 = createMap("map2", { interactive: false, center: map.getCenter(), zoom: map.getZoom() });
  map2Ready = new Promise((resolve) => map2.on("load", () => { addLayers(map2, { ...d, blocks: EMPTY }); resolve(); }));
  map.on("move", () => map2.jumpTo({ center: map.getCenter(), zoom: map.getZoom() }));
  return map2Ready;
}
const swipe = document.getElementById("swipe");
function configSwipe(step) {
  const c = SWIPE[step];
  for (const [el, i] of [[swipe.querySelector(".swipe-tag.l"), 0], [swipe.querySelector(".swipe-tag.r"), 1]]) {
    el.textContent = c.tags[i]; el.style.color = c.colors[i];
  }
  ensureSwipe().then(() => c.left(map2));
}
document.getElementById("swipe-range").addEventListener("input", (e) => swipe.style.setProperty("--x", `${e.target.value}%`));

// steps that cover the map with the chart or the diagram; neither depends on the map, so they show at once
const overlay = (step) => {
  document.getElementById("graphic").classList.toggle("show-chart", step === "profile");
  document.getElementById("graphic").classList.toggle("show-diagram", step === "measured");
  document.getElementById("graphic").classList.toggle("show-swipe", step in SWIPE);
  if (step in SWIPE) configSwipe(step);
};

function enter(step) {
  overlay(step);
  if (!map.getLayer("tracts-fill")) return void (pending = step);
  clearTimeout(timer);
  for (const id of Object.values(GROUPS).flat()) setOpacity(id, 0, FADE_OUT);
  legend.classList.add("off");
  timer = setTimeout(() => apply(step), FADE_OUT);
  map.flyTo({ ...(CAMERA[step] || HOME), duration: FADE_OUT + FADE_IN, essential: true });
}

map.on("load", () => { addLayers(map, { ...d, blocks: { type: "FeatureCollection", features: [] } }); initFade(); enter(pending); });

const steps = [...document.querySelectorAll(".step")];
steps[0].classList.add("is-active");  // the opening card is lit before any scrolling
scrollama().setup({ step: ".step", offset: 0.6 }).onStepEnter(({ element }) => {
  steps.forEach((s) => s.classList.toggle("is-active", s === element));
  enter(element.dataset.step);
});
