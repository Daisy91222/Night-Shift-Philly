// Shared map logic for Story and Explore (site/PLAN.md §0.2, §9). Needs the global `maplibregl` (MapLibre GL JS 5).

export const COLORS = {
  bg: "#0b1020", panel: "#151b2e", text: "#e6e8ef", muted: "#9aa3b5",
  lit: "#f2b84b", poorlyLit: "#5b6b8c", night: "#4cc9f0", owl: "#b388ff", day: "#e6e8ef",
  faster: "#2ec4a6", slower: "#ff6b6b", neutral: "#3a4052", priority: "#f72585", dropped: "#ff6b6b",
};

// data/web/ relative to this module, so the same code works from / (Story) and /site/ (Explore)
const DATA = new URL("../../data/web/", import.meta.url);

export async function loadData(names) {
  const entries = await Promise.all(names.map(async (n) => {
    const r = await fetch(new URL(n, DATA));
    if (!r.ok) throw new Error(`${n}: ${r.status}`);
    return [n.replace(/\.(geo)?json$/, ""), await r.json()];
  }));
  return Object.fromEntries(entries);
}

export const HOME = { center: [-75.135, 40.0], zoom: 10.6 };

export function createMap(container, opts = {}) {
  return new maplibregl.Map({
    container, style: "https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json",
    ...HOME, attributionControl: { compact: true }, hash: false, ...opts,
  });
}

const NONE = ["==", ["get", "route"], ""]; // matches no feature

// Layer groups (what the Explore checkboxes toggle) -> MapLibre layer ids
export const GROUPS = {
  tracts: ["tracts-fill", "tracts-line"],
  catchments: ["catch-day", "catch-main"],
  blocks: ["blocks-priority", "blocks-line"],
  routes: ["routes-line", "routes-up", "routes-drop"],
  stops: ["stops"],
};

/** Add every source and layer once, hidden; views only change filters, paint and visibility. */
export function addLayers(map, d) {
  for (const k of ["tracts", "catchments", "blocks", "routes", "stops"]) map.addSource(k, { type: "geojson", data: d[k] });
  const before = map.getStyle().layers.find((l) => l.type === "symbol")?.id; // keep basemap labels on top
  const add = (l) => map.addLayer({ ...l, layout: { visibility: "none", ...(l.layout || {}) } }, before);

  add({ id: "tracts-fill", type: "fill", source: "tracts", paint: { "fill-color": COLORS.neutral, "fill-opacity": 0.78 } });
  add({ id: "tracts-line", type: "line", source: "tracts", paint: { "line-color": COLORS.bg, "line-width": 0.4, "line-opacity": 0.6 } });
  add({ id: "catch-day", type: "fill", source: "catchments", filter: ["==", ["get", "kind"], "day"],
        paint: { "fill-color": COLORS.day, "fill-opacity": 0.13 } });
  add({ id: "catch-main", type: "fill", source: "catchments", filter: ["==", ["get", "kind"], "night"],
        paint: { "fill-color": COLORS.night, "fill-opacity": 0.35 } });
  add({ id: "blocks-priority", type: "line", source: "blocks", filter: ["get", "priority"],
        layout: { "line-cap": "round" }, paint: { "line-color": COLORS.priority, "line-width": 7, "line-opacity": 0.9 } });
  add({ id: "blocks-line", type: "line", source: "blocks", layout: { "line-cap": "round" },
        paint: { "line-color": ["case", ["get", "poorly_lit"], COLORS.poorlyLit, COLORS.lit], "line-width": 1 } });
  add({ id: "routes-line", type: "line", source: "routes", layout: { "line-join": "round" },
        paint: { "line-color": ["case", ["get", "is_owl"], COLORS.owl, COLORS.night], "line-width": 1.6, "line-opacity": 0.85 } });
  add({ id: "routes-up", type: "line", source: "routes", filter: NONE, layout: { "line-join": "round" },
        paint: { "line-color": COLORS.faster, "line-width": 2, "line-opacity": 0.9 } });
  add({ id: "routes-drop", type: "line", source: "routes", filter: NONE,
        paint: { "line-color": COLORS.dropped, "line-width": 2.4, "line-dasharray": [2, 1.5] } });
  add({ id: "stops", type: "circle", source: "stops", paint: {
    "circle-color": ["case", ["get", "is_owl"], COLORS.owl, COLORS.night],
    "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 1.4, 14, 4],
    "circle-stroke-color": COLORS.bg, "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 10, 0, 14, 1] } });
}

export function showGroups(map, on) {
  for (const [g, ids] of Object.entries(GROUPS))
    for (const id of ids) map.setLayoutProperty(id, "visibility", on.has(g) ? "visible" : "none");
}

/** Diverging fill on a numeric property: faster (negative) teal, 0 neutral, slower (positive) coral; missing transparent. */
export function divergingFill(prop, max) {
  return ["case", ["==", ["typeof", ["get", prop]], "number"],
    ["interpolate", ["linear"], ["get", prop], -max, COLORS.faster, 0, COLORS.neutral, max, COLORS.slower],
    "rgba(0,0,0,0)"];
}

/** A round symmetric scale limit: 95th percentile of |value|, rounded up to 1-2-5 steps. */
export function scaleMax(features, prop) {
  const v = features.map((f) => Math.abs(f.properties[prop])).filter(Number.isFinite).sort((a, b) => a - b);
  const p = v[Math.floor(0.95 * (v.length - 1))] || 1;
  return [1, 2, 5, 10, 20, 30, 50].find((s) => s >= p) || 50;
}

/** Route styling for a scenario: dropped dashed coral, upgraded teal, the rest dimmed. scenario = null resets. */
export function styleRoutes(map, scenario) {
  const st = scenario && ["get", `st_${scenario}`];
  map.setFilter("routes-up", st ? ["==", st, "upgraded"] : NONE);
  map.setFilter("routes-drop", st ? ["==", st, "dropped"] : NONE);
  map.setFilter("routes-line", st ? ["!=", st, "dropped"] : null);
  map.setPaintProperty("routes-line", "line-opacity", scenario ? 0.35 : 0.85);
}

/** Sequential ramps shared by Story and Explore: [value, colour] stops. */
export const RAMPS = {
  access: [[15, "#243050"], [30, "#6c7aa0"], [45, "#dde2f0"]],            // minutes, walk + wait: neutral blue-gray, lighter = slower
  connect: [[20, COLORS.slower], [60, COLORS.neutral], [100, COLORS.faster]], // % of night trips reachable (higher = better)
};

/** Sequential fill on a numeric property; missing values transparent. */
export function seqFill(prop, stops) {
  return ["case", ["==", ["typeof", ["get", prop]], "number"],
    ["interpolate", ["linear"], ["get", prop], ...stops.flat()], "rgba(0,0,0,0)"];
}
