// Explore page (site/PLAN.md §5): control panel, map, legend, summary bar, URL state. Data are read once on load.
import * as Plot from "https://cdn.jsdelivr.net/npm/@observablehq/plot@0.6/+esm";
import { COLORS, RAMPS, addLayers, createMap, divergingFill, loadData, scaleMax, seqFill, showGroups, styleRoutes } from "./map-core.js";
import { VIEWS } from "./views.js";

const LAYER_NAMES = { tracts: "Census tracts (fill)", catchments: "800 m walk catchments", blocks: "Street blocks walked",
  routes: "Night routes", stops: "Night stops" };
// Tour ①–⑥: fixed states for the presentation (site/PLAN.md §10)
const TOUR = ["v=1&s=owl&end=home", "v=2&s=C&end=work", "v=3&s=wait&end=home", "v=4&s=improve_tiers&end=home",
  "v=5&s=no_b1_owl&end=home", "v=6&s=realloc10&end=home"];
const END_NAME = { home: "where commuters live", work: "where they work" };
const SOURCE = "Data: SEPTA GTFS (weekday 18 Nov 2026, 00:00–05:00), ACS & PUMS 2020–24, LODES 2024, OpenStreetMap, "
  + "Philadelphia street poles & 311 outages. Computed in notebooks 00–06c.";

// ---------- small helpers ----------
const $ = (sel) => document.querySelector(sel);
const fx = (x, d = 1) => (Math.abs(x) < 0.5 * 10 ** -d ? 0 : x).toFixed(d);
const signed = (x, d = 1) => { const s = fx(x, d); return +s > 0 ? `+${s}` : +s < 0 ? `−${s.slice(1)}` : s; };
const stat = (k, v, cls = "") => `<div class="stat ${cls}"><span class="v">${v}</span><span class="k">${k}</span></div>`;
const swatch = (color, label, kind = "box") => `<div class="sw"><i class="${kind}" style="--c:${color}"></i>${label}</div>`;

// ---------- page skeleton ----------
const root = $("#explore");
root.innerHTML = `
  <details id="panel"><summary>Controls</summary>
    <h6>View</h6><div id="views"></div>
    <h6 id="sub-h">Option</h6><select id="sub"></select>
    <h6>Commuters</h6><div class="seg" id="end">
      <button data-end="home">Home end</button><button data-end="work">Work end</button></div>
    <h6>Layers</h6><div id="layers"></div>
    <h6>Legend</h6><div id="legend"></div>
    <h6>Tour</h6><div id="tour">${TOUR.map((h, i) => `<a href="#${h}">${"①②③④⑤⑥"[i]}</a>`).join("")}</div>
    <p class="cap">Click a stop, street block or tract for details.</p>
  </details>
  <div id="map"></div>
  <footer id="summary"><div id="stats">Loading map data…</div><div id="chart"></div><p id="source">${SOURCE}</p></footer>`;
if (window.innerWidth > 760) $("#panel").open = true;
// fill the window below the navbar (desktop); on phones the page scrolls instead
const fit = () => { root.style.height = innerWidth > 760 ? `${innerHeight - root.getBoundingClientRect().top - scrollY}px` : ""; };
fit();
addEventListener("resize", () => { fit(); map?.resize(); });

const state = { v: 1, s: null, end: "home", off: new Set() };
let data, map, scen;

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  const view = VIEWS.find((v) => v.id === +h.get("v")) || VIEWS[0];
  state.v = view.id;
  state.s = view.subs.some((s) => s.id === h.get("s")) ? h.get("s") : view.default;
  state.end = h.get("end") === "work" ? "work" : "home";
  const cam = (h.get("cam") || "").split("/").map(Number);
  return cam.length === 3 && cam.every(Number.isFinite) ? { zoom: cam[0], center: [cam[2], cam[1]] } : null;
}

function writeHash() {
  const c = map.getCenter();
  const cam = `${map.getZoom().toFixed(1)}/${c.lat.toFixed(4)}/${c.lng.toFixed(4)}`;
  history.replaceState(null, "", `#v=${state.v}&s=${state.s}&end=${state.end}&cam=${cam}`);
}

const view = () => VIEWS.find((v) => v.id === state.v);
const sub = () => view().subs.find((s) => s.id === state.s);

// ---------- controls ----------
function renderControls() {
  $("#views").innerHTML = VIEWS.map((v) =>
    `<button data-v="${v.id}" class="${v.id === state.v ? "on" : ""}"><b>${v.id}</b> ${v.label}</button>`).join("");
  $("#sub-h").textContent = view().subs[0].scenario ? "Scenario" : { 2: "Hotspot", 3: "Measure" }[state.v] || "Network";
  $("#sub").innerHTML = view().subs.map((s) => {
    const note = s.scenario === "headway_half" ? " (reference)" : state.v === 6 && !s.compare ? " (comparison)" : "";
    const label = s.scenario ? scen[s.scenario].label + note : s.label;
    return `<option value="${s.id}" ${s.id === state.s ? "selected" : ""}>${label}</option>`;
  }).join("");
  for (const b of $("#end").children) b.classList.toggle("on", b.dataset.end === state.end);
  $("#layers").innerHTML = sub().layers.map((g) =>
    `<label><input type="checkbox" data-g="${g}" ${state.off.has(g) ? "" : "checked"}> ${LAYER_NAMES[g]}</label>`).join("");
}

$("#views").addEventListener("click", (e) => {
  const b = e.target.closest("button"); if (!b) return;
  state.v = +b.dataset.v; state.s = view().default; update(true);
});
$("#sub").addEventListener("change", (e) => { state.s = e.target.value; update(true); });
$("#end").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) { state.end = b.dataset.end; update(false); } });
$("#layers").addEventListener("change", (e) => {
  const g = e.target.dataset.g; e.target.checked ? state.off.delete(g) : state.off.add(g); update(false);
});

// ---------- map state ----------
function applyMap() {
  const s = sub(), end = state.end;
  showGroups(map, new Set(s.layers.filter((g) => !state.off.has(g))));

  // view 1: catchment / stops / routes for the OWL lines only or for every night route
  const kind = s.catch || "night", c = kind === "owl" ? COLORS.owl : COLORS.night;
  map.setFilter("catch-main", ["==", ["get", "kind"], kind]);
  map.setPaintProperty("catch-main", "fill-color", c);
  map.setFilter("stops", s.owlOnly ? ["get", "is_owl"] : null);
  styleRoutes(map, s.scenario || null);
  if (s.owlOnly) map.setFilter("routes-line", ["get", "is_owl"]);

  // view 2: block width by the selected end's walking flow
  const w = (add) => ["interpolate", ["linear"], ["get", end], 0, 0.6 + add, 2, 1.2 + add, 10, 2.4 + add, 50, 5 + add, 250, 9 + add];
  map.setPaintProperty("blocks-line", "line-width", w(0));
  map.setPaintProperty("blocks-priority", "line-width", w(4));

  if (s.seq) map.setPaintProperty("tracts-fill", "fill-color", seqFill(s.seq.prop(end), RAMPS[s.seq.ramp]));
  if (s.fill) {
    s.max = scaleMax(data.tracts.features, s.fill(end));
    map.setPaintProperty("tracts-fill", "fill-color", divergingFill(s.fill(end), s.max));
  }
}

// ---------- legend ----------
function renderLegend() {
  const s = sub(), v = view();
  let h = "";
  if (state.v === 1) {
    const [c, n] = s.owlOnly ? [COLORS.owl, "B1 OWL & L1 OWL"] : [COLORS.night, "all night routes"];
    h = swatch(c, `Within an 800 m walk of ${n}`) + swatch(COLORS.day, "Within 800 m of a daytime stop", "box faint")
      + swatch(COLORS.owl, "OWL line / stop", "line") + (s.owlOnly ? "" : swatch(COLORS.night, "Other night route / stop", "line"));
  } else if (state.v === 2) {
    h = swatch(COLORS.lit, "Lit block (≥ 1 working lamp per 100 m)", "line")
      + swatch(COLORS.poorlyLit, "Poorly lit block", "line") + swatch(COLORS.priority, "Priority: top 10% flow and poorly lit", "line thick")
      + swatch(COLORS.night, "Night stop", "dot");
  } else if (s.seq) {
    const r = RAMPS[s.seq.ramp];
    h = `<div class="ramp" style="--a:${r[0][1]};--b:${r[1][1]};--c:${r[2][1]}"></div>
      <div class="ramp-l">${r.map(([v], i) => `<span>${i === 2 && s.seq.top ? s.seq.top : v}</span>`).join("")}</div>
      <p class="cap">${s.seq.label(state.end)}. Uncoloured: no night stop within 1,600 m.</p>` + swatch(COLORS.night, "Night stop", "dot");
  } else {
    const m = s.max;
    h = `<div class="ramp" style="--a:${COLORS.faster};--b:${COLORS.neutral};--c:${COLORS.slower}"></div>
      <div class="ramp-l"><span>−${m}</span><span>0</span><span>+${m}</span></div>
      <p class="cap">Change in walk + wait per commuter (min), tract average, ${END_NAME[state.end]}. Teal = faster.</p>`
      + swatch(COLORS.faster, "Route direction runs more often", "line thick")
      + swatch(COLORS.dropped, "Route removed", "line dash") + swatch(COLORS.night, "Other night route", "line faint");
  }
  $("#legend").innerHTML = h + (v.note ? `<p class="cap">${v.note}</p>` : "");
}

// ---------- summary bar ----------
function renderSummary() {
  const s = sub(), e = state.end;
  $("#chart").innerHTML = "";
  if (s.summary === "coverage") {
    const c = data.coverage[e];
    $("#stats").innerHTML = `<h5>Night-shift commuters within an ${data.coverage.radius_m} m walk of a stop, ${END_NAME[e]}</h5>`
      + stat("daytime stops", `${fx(c.day)}%`) + `<span class="arrow">→</span>`
      + stat(`all night routes · ${data.coverage.stops.night.toLocaleString()} stops`, `${fx(c.night)}%`, s.owlOnly ? "" : "hi")
      + `<span class="arrow">→</span>` + stat(`OWL lines only · ${data.coverage.stops.owl} stops`, `${fx(c.owl)}%`, s.owlOnly ? "hi owl" : "");
  } else if (s.summary === "lastmile") {
    const b = data.baseline[e];
    $("#stats").innerHTML = `<h5>The walk to the night stop, ${END_NAME[e]}</h5>`
      + stat("median walk to the stop", `${Math.round(b.median_walk_m)} m`)
      + stat("walk ≥ 50 m on poorly lit streets", `${fx(b.exposed_pct)}%`)
      + stat("wait at a poorly lit stop", `${fx(b.stop_poorly_lit_pct)}%`)
      + stat("priority blocks", data.baseline.priority_blocks, "hi");
  } else if (s.summary === "wait") {
    const b = data.baseline[e];
    $("#stats").innerHTML = `<h5>Getting onto a night route, ${END_NAME[e]} (median commuter with a stop nearby)</h5>`
      + stat("walk + wait", `${fx(b.median_access_min)} min`, "hi") + stat("of which wait", `${fx(b.median_delay_min)} min`)
      + stat("walk", `${fx(b.median_walk_min)} min`) + stat("share of access time spent waiting", `${fx(b.delay_share_pct, 0)}%`)
      + stat("no night stop within 1,600 m", `${fx(b.no_service_pct)}%`);
  } else if (s.summary === "transfer") {
    const o = data.baseline.od_pct;
    $("#stats").innerHTML = `<h5>Night-shift trips to work within the city (home end; the map is by home tract)</h5>`
      + stat("direct", `${fx(o.A + o.B)}%`, "faster") + stat("one transfer", `${fx(o.C)}%`, "hi")
      + stat("not connected", `${fx(o.D)}%`, "slower") + stat("no night stop at one end", `${fx(o.E)}%`)
      + `<p class="cap">Route topology only: direction, timetables and in-vehicle time are not modelled.</p>`;
  } else {
    const r = scen[s.scenario];
    const inc = r.group === "increase";
    $("#stats").innerHTML = `<h5>${r.label}, ${END_NAME[e]}</h5>`
      + stat("night trips", `${signed(r.trips_pct)}%`)
      + stat("walk + wait per commuter", `${signed(r[`d_${e}`], 2)} min`,
        r[`d_${e}`] <= -0.005 ? "faster" : r[`d_${e}`] >= 0.005 ? "slower" : "")
      + stat("≥ 10 min faster", `${fx(r[`better10_${e}`])}%`)
      + stat("≥ 10 min slower or no stop", `${fx(r[`worse10_${e}`])}%`)
      + (inc ? "" : stat(s.scenario === "headway_x2" ? "walk + wait ≥ 1.5× (home end)" : "on a removed route, ≥ 10 min slower (home end)",
        `${fx(r.affected_home)}%`))
      + (s.compare ? `<p class="cap">Compare ${scen[s.compare].label}: ${signed(scen[s.compare].trips_pct)}% night trips, `
        + `${signed(scen[s.compare][`d_${e}`], 2)} min per commuter.</p>` : "")
      + `<p class="cap">Safety barely moves: poorly lit walk or stop worsens for ${fx(r.safety_home, 2)}% of commuters (home end).</p>`;
    renderEquity(s.scenario, r);
  }
}

function renderEquity(id, r) {
  const rows = data.equity.rows.filter((d) => d.scenario === id);
  const [key, unit, title] = id === "headway_x2" ? ["mean_d_min", " min", "min added per commuter"]
    : r.group !== "decrease" ? ["better_pct", "%", "share ≥ 10 min faster"] : ["affected_pct", "%", "share affected"];
  const color = r.group === "decrease" ? COLORS.slower : COLORS.faster;
  const chart = Plot.plot({
    width: 230, height: 110, marginTop: 16, marginBottom: 20, marginLeft: 8, marginRight: 8,
    style: { background: "transparent", color: COLORS.muted, fontSize: "10px" },
    x: { domain: [1, 2, 3, 4], tickFormat: (q) => (q === 1 ? "Q1 fewest" : q === 4 ? "Q4 most" : `Q${q}`), label: null, tickSize: 0 },
    y: { axis: null, domain: [0, Math.max(1, ...rows.map((d) => d[key]))] },
    marks: [Plot.barY(rows, { x: "q", y: key, fill: color }), Plot.ruleY([0], { stroke: COLORS.muted }),
      Plot.text(rows, { x: "q", y: key, text: (d) => fx(d[key]) + unit, dy: -7, fill: COLORS.text })],
  });
  $("#chart").innerHTML = `<h5>By car-free quartile of tract (home end): ${title}</h5>`;
  $("#chart").append(chart);
}

// ---------- detail cards (click) ----------
const popup = new maplibregl.Popup({ maxWidth: "300px", className: "card", anchor: "left" });
const row = (k, v) => `<tr><th>${k}</th><td>${v}</td></tr>`;
const yes = (b) => (b ? "yes" : "no");

function showCard(e) {
  const pick = (layers) => map.queryRenderedFeatures(e.point, { layers: layers.filter((l) => map.getLayer(l)) })[0];
  const f = pick(["stops"]) || pick(["blocks-priority", "blocks-line"]) || pick(["tracts-fill"]);
  if (!f) return popup.remove();
  const p = f.properties, s = sub(), end = state.end, el = document.createElement("div");
  if (f.layer.id === "stops") {
    const sc = s.scenario, base = p.users_home, now = sc ? p[`u_${sc}_home`] : null;
    el.innerHTML = `<h6>${p.name}</h6><table>${row("Night routes", p.routes)}${row("Best headway", `${fx(p.best_headway, 0)} min`)}
      ${row("Poorly lit stop", p.poorly_lit == null ? "not rated" : yes(p.poorly_lit))}
      ${row("Commuters choosing it (home)", sc ? `${fx(base, 0)} → ${fx(now ?? 0, 0)}` : fx(base, 0))}
      ${row("Commuters choosing it (work)", fx(p.users_work, 0))}</table>`
      + (sc ? `<p class="cap">Home end, baseline → ${scen[sc].label}.</p>` : "");
  } else if (f.layer.id.startsWith("blocks")) {
    el.innerHTML = `<h6>${p.name || "Unnamed street"}</h6><table>${row("Night walkers from home", fx(p.home))}
      ${row("Night walkers to work", fx(p.work))}${row("Working lamps per 100 m", fx(p.density))}
      ${row("Poorly lit", yes(p.poorly_lit))}${row("Priority block", yes(p.priority))}</table>`;
  } else {
    el.innerHTML = `<h6>Tract ${p.geoid}</h6><table>${row("Night-shift commuters living here", fx(p.night, 0))}
      ${row("Commuters without a car", `${fx(100 * p.carfree_share, 0)}%`)}
      ${row("Mean walk + wait (home / work)", `${p.base_home == null ? "–" : fx(p.base_home)} / ${p.base_work == null ? "–" : fx(p.base_work)} min`)}
      ${row("Trips to work: direct or one transfer", p.connected_pct == null ? "–" : `${fx(p.connected_pct, 0)}%`)}</table>`;
    const subs = view().subs.filter((x) => x.scenario && typeof p[`d_${x.scenario}_${end}`] === "number");
    if (subs.length) {
      const rows = subs.map((x) => ({ label: scen[x.scenario].label, v: p[`d_${x.scenario}_${end}`], on: x.id === s.id }));
      el.append(Plot.plot({
        width: 270, height: 18 * rows.length + 40, marginLeft: 120, marginRight: 40, insetLeft: 30,
        style: { background: "transparent", color: COLORS.muted, fontSize: "10px" },
        x: { label: `Δ walk + wait, ${end} end (min)`, grid: true }, y: { label: null, domain: rows.map((r) => r.label) },
        marks: [Plot.barX(rows, { x: "v", y: "label", fill: (r) => (r.v < 0 ? COLORS.faster : COLORS.slower), fillOpacity: (r) => (r.on ? 1 : 0.5) }),
          Plot.ruleX([0], { stroke: COLORS.muted }),
          Plot.text(rows, { x: "v", y: "label", text: (r) => signed(r.v, 1), dx: 4, textAnchor: "start", fill: COLORS.text })],
      }));
    }
  }
  popup.setLngLat(e.lngLat).setDOMContent(el).addTo(map);
}

function update(moveCamera) {
  popup.remove();
  renderControls();
  applyMap();
  renderLegend();
  renderSummary();
  if (moveCamera) map.flyTo({ ...sub().camera, duration: 1200 });
  else writeHash();
}

// ---------- boot ----------
const cam = readHash();
map = createMap("map", cam || {});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
const [d] = await Promise.all([
  loadData(["tracts.geojson", "catchments.geojson", "blocks.geojson", "routes.geojson", "stops.geojson",
    "coverage.json", "baseline.json", "scenarios.json", "equity.json"]),
  new Promise((r) => map.once("load", r)),
]);
data = d;
scen = Object.fromEntries(data.scenarios.map((r) => [r.id, r]));
addLayers(map, data);
map.on("moveend", writeHash);
addEventListener("hashchange", () => { const c = readHash(); update(!c); if (c) map.jumpTo(c); });
map.on("click", showCard);
for (const l of ["stops", "blocks-line", "blocks-priority", "tracts-fill"]) {
  map.on("mouseenter", l, () => { map.getCanvas().style.cursor = "pointer"; });
  map.on("mouseleave", l, () => { map.getCanvas().style.cursor = ""; });
}
update(!cam);
