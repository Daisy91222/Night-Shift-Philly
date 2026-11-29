"""Step 6c: sensitivity. One parameter is changed at a time by overriding config values; steps 4, 5b and 6 are re-run."""
from contextlib import nullcontext
from unittest.mock import patch

import pandas as pd

import config
from src import access, scenarios


def run_variant(net, stop_routes, demand, stops, edges, edge_light, stop_light, snodes, specs: dict, overrides: dict):
    """Re-run the baseline and every scenario in `specs` ({name: apply_scenario arguments}) with the config values in
    `overrides` (e.g. {"N_CANDIDATE_STOPS": 10}). Each variant searches its own candidate stops and keeps them fixed across its
    scenarios, as in step 6. Returns (baseline {end: res}, {(scenario, end): scenarios.compare table})."""
    with patch.multiple(config, **overrides) if overrides else nullcontext():
        cands = {e: access.nearest_stops(net, d.index, stops) for e, (d, _) in demand.items()}
        run = lambda sr: scenarios.run_scenario(net, sr, demand, stops, edges, edge_light, stop_light, snodes, cands)
        base = run(stop_routes)
        cmp = {}
        for name, kw in specs.items():
            r = run(scenarios.apply_scenario(stop_routes, **kw))
            for e in demand:
                cmp[(name, e)] = scenarios.compare(base[e][0], r[e][0], kw, name)
    return {e: base[e][0] for e in demand}, cmp


def top_set(s: pd.Series, share: float = config.SENS_HOTSPOT_TOP) -> set:
    """Index of the largest `share` of non-missing values (hotspots)."""
    s = s.dropna()
    return set(s.nlargest(max(1, round(share * len(s)))).index)


def jaccard(a: set, b: set) -> float:
    """Overlap of two sets: shared ÷ either."""
    return len(a & b) / len(a | b) if a | b else float("nan")
