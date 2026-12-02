// Explore: the baseline service map plus the service scenarios of notebooks 06–06c (site/PLAN.md §5, revised 12-01).
// Labels, groups and numbers come from data/web/scenarios.json; this file only orders the list and describes each change.

export const GROUPS = [
  { name: "Baseline", ids: ["baseline"] },
  { name: "Less service", ids: ["headway_x2", "no_b1_owl", "no_l1_owl"] },
  { name: "More service", ids: ["improve_tiers", "improve_cap15", "improve_top10", "headway_half"] },
  { name: "Cost-saving", ids: ["trim_zero", "trim_greedy10", "trim_greedy20", "realloc10"] },
];

// What each scenario changes in the night stop × route table (notebook 06, sections 2 and 8)
export const DESCRIBE = {
  baseline: "Night service as scheduled on a weekday in November 2026.",
  headway_x2: "Every night headway doubled: half the night trips.",
  headway_half: "Reference: every night headway halved, twice the night trips.",
  no_b1_owl: "B1 OWL removed, the night bus that replaces the Broad Street Line.",
  no_l1_owl: "L1 OWL removed, the night bus that replaces the Market–Frankford Line.",
  improve_tiers: "Headways over 30 min cut to 30, over 60 min cut to 60; routes at 30 min or better unchanged.",
  improve_cap15: "No night route runs less often than every 15 minutes.",
  improve_top10: "Service doubled on the 10 routes whose feeder streets carry the most night walkers.",
  trim_zero: "The routes that no night-shift commuter in the city chooses are dropped.",
  trim_greedy10: "Routes dropped from the least access lost per trip saved, until 10% of night trips are saved.",
  trim_greedy20: "Routes dropped from the least access lost per trip saved, until 20% of night trips are saved.",
  realloc10: "The trips saved by the 10% least-loss cuts are spent on the slowest well-used route directions: same budget.",
};

// Presentation shortcuts (site/PLAN.md §10)
export const SHORTCUTS = ["baseline", "headway_x2", "no_b1_owl", "improve_tiers", "realloc10"];

// Equity measures in or_table.csv (notebook 06b): highest vs lowest quartile of each tract measure
export const MEASURES = { car_free: "Car-free share", poverty: "Poverty rate", black: "Black share", hispanic: "Hispanic share",
  income_k: "Median income" };
