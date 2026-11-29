"""Step 4: access. Written as "stop × route table in → each node's choice out" so step 6 can call it repeatedly.

Efficiency = walk time + schedule delay (0.5 × single-route headway).
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config


def walk_minutes(distance_m):
    return distance_m / config.WALK_SPEED_MPS / 60


def schedule_delay(headway_min):
    """Schedule delay: average time lost to fitting the timetable, not time spent waiting at the stop (capped at
    config.SCHEDULE_DELAY_CAP minutes when set; read at call time so step 6c can change both)."""
    return (config.SCHEDULE_DELAY_FACTOR * headway_min).clip(upper=config.SCHEDULE_DELAY_CAP)


def nearest_stops(net, nodes: pd.Index, stops: gpd.GeoDataFrame, n: int | None = None,
                  max_dist_m: float = config.SEARCH_RADIUS_M, category: str = "stops") -> pd.DataFrame:
    """pandana nearest_pois: the n nearest stops (not stop × route pairs) to each node within max_dist_m of network distance.

    Returns a long table: node_id, rank, stop_id, walk_m. Nodes with no stop in range have no rows.
    n defaults to config.N_CANDIDATE_STOPS, read at call time so step 6c can change it.
    """
    n = n or config.N_CANDIDATE_STOPS
    s = stops.reset_index(drop=True)
    net.set_pois(category, max_dist_m, n, s.geometry.x, s.geometry.y)
    r = net.nearest_pois(max_dist_m, category, num_pois=n, include_poi_ids=True).loc[nodes]
    long = pd.concat([pd.DataFrame({"node_id": r.index, "rank": k, "poi": r[f"poi{k}"].to_numpy(), "walk_m": r[k].to_numpy()})
                      for k in range(1, n + 1)], ignore_index=True).dropna(subset=["poi"])
    long["stop_id"] = s.stop_id.to_numpy()[long.poi.astype(int)]
    return long.drop(columns="poi")


def choose_stop_route(candidates: pd.DataFrame, stop_routes: pd.DataFrame) -> pd.DataFrame:
    """Expand candidate stops to every route serving them and mark the pair with the smallest walk + schedule delay.

    Returns every candidate: node_id, stop_id, route_id, route_short_name, direction_id, walk_m, walk_min, delay_min,
    access_min, is_chosen.
    """
    c = candidates.merge(stop_routes[["stop_id", "route_id", "route_short_name", "direction_id", "headway_min"]], on="stop_id")
    c["walk_min"] = walk_minutes(c.walk_m)
    c["delay_min"] = schedule_delay(c.headway_min)
    c["access_min"] = c.walk_min + c.delay_min
    c["is_chosen"] = c.index.isin(c.groupby("node_id").access_min.idxmin())
    return c.drop(columns=["rank", "headway_min"])


def run_access(net, nodes: pd.Index, stop_routes: pd.DataFrame, stops: gpd.GeoDataFrame,
               candidates: pd.DataFrame | None = None):
    """Full step 4 pipeline (called once per scenario in step 6): nearest_stops → choose_stop_route.

    Without `candidates`, the 3 nearest stops that still have a route in stop_routes are searched (step 4).
    With `candidates` (the baseline nearest_stops table: node_id, rank, stop_id, walk_m), each node keeps its baseline candidate
    stops and only re-chooses among the routes still serving them; nodes whose candidate stops have all lost service search the
    nearest live stops again (flagged `fallback`). Step 6 uses this so that removing a route can only make a node slower, never let a farther, more
    frequent stop into its candidate set. Returns (chosen, candidates); chosen has one row per node, and nodes with no stop
    within the search radius get no_service = True and NaN access.
    """
    live = stops[stops.stop_id.isin(stop_routes.stop_id)]
    if candidates is None:
        cand = choose_stop_route(nearest_stops(net, nodes, live), stop_routes)
    else:
        cand = choose_stop_route(candidates[candidates.node_id.isin(nodes)], stop_routes)
        lost = nodes[~nodes.isin(cand.node_id)]
        if len(lost):
            cand = pd.concat([cand, choose_stop_route(nearest_stops(net, lost, live, category="fallback"), stop_routes)],
                             ignore_index=True)
    chosen = cand[cand.is_chosen].drop(columns="is_chosen").set_index("node_id").reindex(nodes)
    chosen["no_service"] = chosen.stop_id.isna()
    chosen["fallback"] = chosen.index.isin(lost) if candidates is not None else False
    return chosen.rename_axis("node_id").reset_index(), cand


def coverage(net, nodes: pd.Index, stops: gpd.GeoDataFrame, radius_m: float = config.COVERAGE_RADIUS_M,
             category: str = "coverage") -> pd.Series:
    """Whether each node has a stop within radius_m of network distance (boolean, indexed by node_id)."""
    return nearest_stops(net, nodes, stops, n=1, max_dist_m=radius_m, category=category).set_index("node_id") \
        .walk_m.le(radius_m).reindex(nodes, fill_value=False)


def detour_ratio(network_m: pd.Series, euclid_m: pd.Series) -> pd.Series:
    """Detour ratio = network distance ÷ straight-line distance; NaN when the straight line is under DETOUR_MIN_EUCLID_M."""
    return (network_m / euclid_m).where(euclid_m >= config.DETOUR_MIN_EUCLID_M)
