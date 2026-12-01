// Explore views × sub-views (site/PLAN.md §5.2). Each sub-view: {id, label, scenario, layers, fill, summary, camera, ...}.
// fill: null (no tract colour) or (end) => property name in tracts.geojson (diverging scenario change).
// seq: sequential tract colour instead: {prop: (end) => property, ramp: key of RAMPS in map-core.js, label}.

const CITY = { center: [-75.135, 40.0], zoom: 10.6 };
const scen = (id, layers = ["tracts", "routes"]) => ({
  id, scenario: id, layers, fill: (end) => `d_${id}_${end}`, summary: "scenario", camera: CITY,
});

export const VIEWS = [
  {
    id: 1, label: "Night coverage", default: "night",
    note: "Faint white: area within an 800 m walk of a daytime stop, for reference.",
    subs: [
      { id: "owl", label: "Only the two OWL lines", layers: ["catchments", "stops", "routes"], catch: "owl", owlOnly: true,
        fill: null, summary: "coverage", camera: CITY },
      { id: "night", label: "All night routes", layers: ["catchments", "stops", "routes"], catch: "night", owlOnly: false,
        fill: null, summary: "coverage", camera: CITY },
    ],
  },
  {
    id: 2, label: "Last mile", default: "C",
    note: "Line width: night-shift commuters walking the block to or from their night stop.",
    subs: [
      { id: "A", label: "A · Roxborough–Manayunk", camera: { center: [-75.218, 40.029], zoom: 13.6 } },
      { id: "B", label: "B · Center City", camera: { center: [-75.162, 39.951], zoom: 14.2 } },
      { id: "C", label: "C · South Broad / Navy Yard", camera: { center: [-75.172, 39.898], zoom: 13.6 } },
      { id: "city", label: "Whole city", camera: CITY },
    ].map((s) => ({ ...s, layers: ["blocks", "stops"], fill: null, summary: "lastmile" })),
  },
  {
    id: 3, label: "Night travel", default: "wait",
    subs: [
      { id: "wait", label: "Walk + wait to a night route", layers: ["tracts", "stops"], fill: null, summary: "wait", camera: CITY,
        seq: { prop: (end) => `base_${end}`, ramp: "access", label: (end) => `Mean walk + wait, ${end} end (minutes; lighter = slower)`, top: "45+" } },
      { id: "transfer", label: "Direct or one transfer to work", layers: ["tracts", "stops"], fill: null, summary: "transfer", camera: CITY,
        seq: { prop: () => "connected_pct", ramp: "connect", label: () => "Night trips to work reachable directly or with one transfer, by home tract (%)" } },
    ],
  },
  {
    id: 4, label: "More service", default: "improve_tiers",
    subs: ["improve_tiers", "improve_cap15", "improve_top10", "headway_half"].map((s) => scen(s)),
  },
  {
    id: 5, label: "Less service", default: "no_b1_owl",
    subs: ["headway_x2", "no_b1_owl", "no_l1_owl", "trim_zero", "trim_greedy10", "trim_greedy20"].map((s) => scen(s)),
  },
  {
    id: 6, label: "Cut & reinvest", default: "realloc10",
    note: "Same budget: the trips saved by the 10% least-loss cuts are spent on the slowest well-used route directions.",
    subs: [{ ...scen("realloc10"), compare: "improve_tiers" }, scen("improve_tiers")],
  },
];
