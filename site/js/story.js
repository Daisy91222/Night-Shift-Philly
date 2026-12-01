// Story page (site/PLAN.md §6): Scrollama steps -> map state. Every number in the text is filled from data/web/ via [data-k].
import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6/+esm";
import { COLORS, HOME, RAMPS, loadData, createMap, addLayers, showGroups, divergingFill, scaleMax, seqFill, styleRoutes } from "./map-core.js";

const d = await loadData(["tracts.geojson", "routes.geojson", "stops.geojson", "catchments.geojson", "coverage.json",
  "baseline.json", "scenarios.json", "profile.json", "equity.json"]);
const S = Object.fromEntries(d.scenarios.map((s) => [s.id, s]));
const P = (v, c) => d.profile.profile.find((r) => r.variable === v && r.category === c);
const eq = (s, q) => d.equity.rows.find((r) => r.scenario === s && r.q === q);
const n0 = (x) => Math.round(x).toLocaleString("en-US"), n1 = (x) => Math.abs(x).toFixed(1), pct = (x) => (100 * x).toFixed(0);
const od = d.baseline.od_pct;

// ---- numbers in the text ---------------------------------------------------------------------------------------
const K = {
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
  od_direct: n0(od.A + od.B), od_transfer: n0(od.C), od_none: n0(od.D), od_nostop: n0(od.E),
  b1_aff: n1(S.no_b1_owl.affected_home), b1_q4: n1(eq("no_b1_owl", 4).affected_pct), b1_q1: n1(eq("no_b1_owl", 1).affected_pct),
  b1_trips: n0(-S.no_b1_owl.trips_pct), trim_trips: n0(-S.trim_greedy10.trips_pct), trim_d: Math.abs(S.trim_greedy10.d_home).toFixed(2),
  re_d: n1(S.realloc10.d_home), re_trips: n1(S.realloc10.trips_pct), tiers_d: n1(S.improve_tiers.d_home), tiers_trips: n0(S.improve_tiers.trips_pct),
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
  width: 560, height: 470, marginLeft: 190, marginRight: 40, style: { background: "transparent", color: COLORS.text, fontSize: "12px" },
  x: { label: "Share of commuters (%)", grid: true }, y: { label: null, domain: rows.map((r) => r.label) }, fy: { axis: null, domain: ["Night shift", "Day"] },
  color: { domain: ["Night shift", "Day"], range: [COLORS.night, COLORS.muted], legend: true },
  marks: [Plot.barX(rows, { x: "v", y: "label", fill: "who", fy: "who" }),
    Plot.text(rows, { x: "v", y: "label", fy: "who", text: (r) => r.v.toFixed(0) + "%", textAnchor: "start", dx: 4, fill: COLORS.text })],
}), Object.assign(document.createElement("p"), { className: "story-source",
  textContent: "Source: ACS PUMS 2020–2024, Philadelphia residents who commute (data/web/profile.json)." }));

// ---- map states -----------------------------------------------------------------------------------------------------
const map = createMap("map", { interactive: false });
const legend = document.getElementById("legend");
const ramp = (stops, label) => `<div class="ramp-label">${label}</div><div class="ramp" style="background:linear-gradient(90deg,${stops.map((s) => s[1]).join(",")})"></div>
  <div class="ramp-ticks">${stops.map((s) => `<span>${s[0]}</span>`).join("")}</div>`;
const sw = (c, t, line) => `<div class="sw"><i style="background:${c};${line ? "height:3px" : ""}"></i>${t}</div>`;
const fill = (expr) => map.setPaintProperty("tracts-fill", "fill-color", expr);
const BIVAR = ["match", ["get", "bivar_class"], "3-3", "#1f6fb2", ["3-2", "2-3"], "#7fb3dd", "rgba(0,0,0,0)"];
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
  open: () => (showGroups(map, new Set(["routes"])), sw(COLORS.owl, "B1 OWL and L1 OWL", true) + sw(COLORS.night, "Other night routes", true)),
  profile: () => null, measured: () => null,
  bivar: () => (showGroups(map, new Set(["tracts"])), fill(BIVAR),
    sw("#1f6fb2", "Top third on both night-shift density and car-free share") + sw("#7fb3dd", "Top third on one, middle third on the other")),
  owl: () => (showGroups(map, new Set(["catchments", "routes", "stops"])), catchment("owl"),
    sw(COLORS.owl, "Within 800 m of a B1 / L1 OWL stop") + sw(COLORS.day, "Within 800 m of a daytime stop (reference)")),
  night: () => (showGroups(map, new Set(["catchments", "routes", "stops"])), catchment("night"),
    sw(COLORS.night, "Within 800 m of any night stop") + sw(COLORS.day, "Within 800 m of a daytime stop (reference)")),
  wait: () => (showGroups(map, new Set(["tracts"])), fill(interp("base_home", ACCESS)),
    ramp(ACCESS.map(([v, c]) => [v === 45 ? "45+" : v, c]), "Mean access time, home end (minutes)")),
  walk: () => {
    if (!blocksLoaded) { blocksLoaded = true; loadData(["blocks.geojson"]).then((b) => map.getSource("blocks").setData(b.blocks)); }
    showGroups(map, new Set(["blocks", "stops"]));
    const w = (add) => ["interpolate", ["linear"], ["get", "total"], 0, 0.6 + add, 2, 1.2 + add, 10, 2.4 + add, 50, 5 + add, 250, 9 + add];
    map.setPaintProperty("blocks-line", "line-width", w(0)); map.setPaintProperty("blocks-priority", "line-width", w(4));
    return sw(COLORS.lit, "Lit block (width = night walkers)", true) + sw(COLORS.poorlyLit, "Poorly lit block", true)
      + sw(COLORS.priority, "Priority block: busy and poorly lit", true);
  },
  transfer: () => (showGroups(map, new Set(["tracts"])), fill(interp("connected_pct", CONNECT)),
    ramp(CONNECT.map(([v, c]) => [v + "%", c]), "Night trips to work reachable directly or with one transfer")),
  cut: () => (showGroups(map, new Set(["tracts", "routes"])), scenario("no_b1_owl")),
  realloc: () => (showGroups(map, new Set(["tracts", "routes"])), scenario("realloc10")),
  end: () => (showGroups(map, new Set(["routes"])), ""),
};
// blocks start empty and load only when the walking step is reached (7.6 MB)
let pending = "open";
const CAMERA = { walk: { center: [-75.172, 39.898], zoom: 13.6 } };

function enter(step) {
  if (!map.getLayer("tracts-fill")) return void (pending = step);
  styleRoutes(map, null); map.setFilter("stops", null); map.setFilter("routes-line", null);
  const html = STEPS[step]?.();
  const chart = html === null;
  document.getElementById("graphic").classList.toggle("show-chart", chart);
  legend.innerHTML = chart ? "" : html;
  legend.hidden = chart || !html;
  map.flyTo({ ...(CAMERA[step] || HOME), duration: 1400, essential: true });
}

map.on("load", () => { addLayers(map, { ...d, blocks: { type: "FeatureCollection", features: [] } }); enter(pending); });

const steps = [...document.querySelectorAll(".step")];
scrollama().setup({ step: ".step", offset: 0.6 }).onStepEnter(({ element }) => {
  steps.forEach((s) => s.classList.toggle("is-active", s === element));
  enter(element.dataset.step);
});
