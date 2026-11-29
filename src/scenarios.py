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
