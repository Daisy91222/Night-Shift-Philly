"""Step 6: service scenarios. A scenario only modifies the stop × route table, then steps 4 and 5b are re-run."""
import pandas as pd

import config
from src import access, corridors


def apply_scenario(stop_routes: pd.DataFrame, headway_multiplier: float = 1, only_routes: list[str] = (),
                   headway_cap: float | None = None, headway_tiers: list = (), headway_upgrade: dict | None = None,
                   drop_routes: list[str] = ()) -> pd.DataFrame:
    """Return the modified stop × route table.

    - headway_multiplier: multiply headways by this factor (doubled headways = 2, doubled service = 0.5)
    - only_routes: apply the multiplier to these routes only (by route_short_name); empty = every route
    - headway_cap: headways longer than this many minutes are shortened to it
    - headway_tiers: [(above, new), ...] in rising order; headways longer than `above` become `new`, later tiers overriding
      earlier ones, e.g. [(30, 30), (60, 60)]: over 30 and up to 60 min -> 30 min, over 60 min -> 60 min
    - headway_upgrade: {(route_short_name, direction_id): headway}; that route direction runs at least this often at every stop
      (new headway = the shorter of the current one and this value)
    - drop_routes: remove all rows of these routes (by route_short_name)
    """
    out = stop_routes.copy()
    missing = (set(drop_routes) | set(only_routes)) - set(out["route_short_name"])
    if missing:
        raise ValueError(f"Routes not found in GTFS: {missing}; check the spelling in config.SCENARIOS")
    out = out[~out["route_short_name"].isin(drop_routes)]
    hit = out["route_short_name"].isin(only_routes) if len(only_routes) else pd.Series(True, index=out.index)
    out["headway_min"] = out["headway_min"].where(~hit, out["headway_min"] * headway_multiplier)
    if headway_cap is not None:
        out["headway_min"] = out["headway_min"].clip(upper=headway_cap)
    h = out["headway_min"].copy()
    for above, new in headway_tiers:
        out.loc[h > above, "headway_min"] = new
    if headway_upgrade:
        key = pd.Series(list(zip(out["route_short_name"], out["direction_id"])), index=out.index)
        out["headway_min"] = out["headway_min"].clip(upper=key.map(headway_upgrade).fillna(float("inf")))
    return out


def night_trips(stop_routes: pd.DataFrame, window_min: float = config.NIGHT_WINDOW_MIN) -> float:
    """Night trips run in the window, summed over route × direction (each counted at its busiest stop): window ÷ headway."""
    return (window_min / stop_routes.groupby(["route_short_name", "direction_id"]).headway_min.min()).sum()


def run_scenario(net, stop_routes: pd.DataFrame, demand: dict, stops, edges, edge_light, stop_light, snodes,
                 base_candidates: dict | None = None):
    """Run one scenario's stop × route table through steps 4 and 5b for every end.

    demand: {end: (node table indexed by node_id with weight columns, list of weight columns)}.
    base_candidates: {end: baseline nearest_stops table}; when given, nodes keep their baseline candidate stops (access.run_access).
    Returns {end: (res, candidates, edge_flows)}; res has one row per node: weights, stop_id, route_short_name, walk_min,
    delay_min, access_min, no_service, poorly_lit_walk_m, stop_poorly_lit.
    """
    out = {}
    for end, (d, wcols) in demand.items():
        chosen, cand = access.run_access(net, d.index, stop_routes, stops, (base_candidates or {}).get(end))
        res = d[wcols].join(chosen.set_index("node_id"))
        flows, saf = corridors.run_corridors(net, res.reset_index(), wcols, edges, edge_light, stop_light, snodes)
        res = res.join(saf.set_index("node_id")[["poorly_lit_walk_m", "stop_poorly_lit"]])
        out[end] = (res, cand, flows)
    return out


def compare(base: pd.DataFrame, scen: pd.DataFrame, spec: dict, name: str) -> pd.DataFrame:
    """Per node: scenario result joined with the baseline, changes (d_*), loss of service, route change and the affected flags.

    base, scen: `res` tables from run_scenario (one end). spec: the scenario's apply_scenario arguments. Nodes whose candidate
    stops all lost service re-search farther stops (`fallback`); a gain there is an artefact of the candidate rule and counts as 0.
    """
    d = scen.join(base[["stop_id", "route_short_name", "walk_min", "delay_min", "access_min", "no_service", "poorly_lit_walk_m",
                        "stop_poorly_lit"]], rsuffix="_b")
    both = ~d.no_service & ~d.no_service_b
    for c in ["walk_min", "delay_min", "access_min", "poorly_lit_walk_m"]:
        d["d_" + c] = (d[c] - d[c + "_b"]).where(both)
    gain = d.fallback.fillna(False).astype(bool) & (d.d_access_min < 0)
    d.loc[gain, ["d_walk_min", "d_delay_min", "d_access_min"]] = 0
    d["fallback_gain"] = gain
    d["lost_service"] = d.no_service & ~d.no_service_b
    d["route_changed"] = both & (d.route_short_name != d.route_short_name_b)
    drop = spec.get("drop_routes", [])
    if drop:
        d["affected"] = d.route_short_name_b.isin(drop) & ((d.d_access_min >= config.AFFECTED_DELTA_MIN) | d.lost_service)
    elif name == "headway_x2":
        d["affected"] = both & (d.access_min >= config.AFFECTED_RATIO * d.access_min_b)
    else:
        d["affected"] = d.d_access_min <= -config.AFFECTED_DELTA_MIN
    d["worse_10"] = (d.d_access_min >= config.AFFECTED_DELTA_MIN) | d.lost_service
    d["better_10"] = d.d_access_min <= -config.AFFECTED_DELTA_MIN
    d["safety_affected"] = both & ((d.d_poorly_lit_walk_m >= config.SAFETY_DELTA_M) |
                                   (d.stop_poorly_lit.fillna(False).astype(bool) & ~d.stop_poorly_lit_b.fillna(False).astype(bool)))
    return d


def tract_table(cmp: dict, node_tract: pd.Series, main_w: dict) -> pd.DataFrame:
    """Per scenario × end × tract (from {(scenario, end): compare table}): commuters (main weight), affected and safety-affected
    commuters, and the mean change in access minutes among commuters served in both runs."""
    tr = []
    for (n, e), d in cmp.items():
        w = main_w[e]
        x = d.assign(t=d.index.map(node_tract), a=d.affected * d[w], s=d.safety_affected * d[w], v=d.d_access_min * d[w],
                     ww=d[w].where(d.d_access_min.notna()))
        g = x.groupby("t")[[w, "a", "s", "v", "ww"]].sum()
        tr.append(pd.DataFrame({"scenario": n, "end": e, "tract_geoid": g.index, "commuters": g[w], "affected": g.a,
                                "safety_affected": g.s, "mean_d_access_min": g.v / g.ww}))
    return pd.concat(tr)
