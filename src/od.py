"""Step 4b: OD connectivity, a route-topology check. For each night-shift commuting flow: can a night route near home reach the
workplace directly, or with one transfer? Timetables, direction and in-vehicle time are not checked. Written as functions so
step 6 can re-run the classification for every scenario.
"""
import geopandas as gpd
import pandas as pd

import config

SI = ["SI01", "SI02", "SI03"]
CLASSES = {"A": "Chosen route reaches work", "B": "Another nearby route reaches work", "C": "One transfer",
           "D": "Not connected", "E": "No night stop at an end"}


def night_od_flows(od: pd.DataFrame, si_share: pd.DataFrame, work_blocks: pd.DataFrame, lookup: pd.DataFrame,
                   weight: str = "w_pums") -> pd.DataFrame:
    """Night-shift flows from home node to work block.

    od: LODES OD rows with both ends in Philadelphia. Night flow = Σ SIk jobs × p_SIk; each work block is then scaled so that
    its inflow equals its step 2 work-end count (OD supplies the destinations, step 2 the totals). Each home block's flow is
    split to its nodes with the step 2 block → node shares. Returns node_id, h_geocode, w_geocode, flow.
    """
    p = si_share.set_index("SI").p[SI]
    f = od.assign(night=od[SI].to_numpy() @ p.to_numpy())
    target = work_blocks.set_index("block_geoid")[weight]
    f["flow"] = f.night * f.w_geocode.map(target / f.groupby("w_geocode").night.sum())
    f = f[f.flow > 0].merge(lookup[["block_geoid", "node_id", "share"]], left_on="h_geocode", right_on="block_geoid")
    return f.assign(flow=f.flow * f.share)[["node_id", "h_geocode", "w_geocode", "flow"]]


def route_adjacency(stop_routes: pd.DataFrame, stops: gpd.GeoDataFrame,
                    radius_m: float = config.TRANSFER_RADIUS_M) -> pd.DataFrame:
    """Pairs of night routes (r1, r2, both directions) that share a stop or have stops within radius_m straight-line distance."""
    s = stops.loc[stops.stop_id.isin(stop_routes.stop_id), ["stop_id", "geometry"]]
    near = gpd.sjoin(s, s.assign(geometry=s.buffer(config.m_to_ft(radius_m))), predicate="within")
    r = stop_routes[["stop_id", "route_short_name"]].drop_duplicates()
    adj = (near[["stop_id_left", "stop_id_right"]]
           .merge(r.rename(columns={"stop_id": "stop_id_left", "route_short_name": "r1"}))
           .merge(r.rename(columns={"stop_id": "stop_id_right", "route_short_name": "r2"})))
    return adj.loc[adj.r1 != adj.r2, ["r1", "r2"]].drop_duplicates().reset_index(drop=True)


def od_connectivity(flows: pd.DataFrame, chosen_home: pd.DataFrame, cand_home: pd.DataFrame, cand_work: pd.DataFrame,
                    lookup: pd.DataFrame, adj: pd.DataFrame) -> pd.DataFrame:
    """Add `category` (A–E, first rule that holds) to each flow.

    R(h) = routes among the home node's step 4 candidates; R(w) = union of candidate routes over all nodes of the work block.
    E: R(h) or R(w) is empty; A: the home node's chosen route is in R(w); B: R(h) ∩ R(w) is not empty;
    C: a route in R(h) and a route in R(w) are transferable; D: none of these.
    Home nodes with the same chosen route and R(h) are classified together, so each distinct (home routes, work block) pair is
    checked once.
    """
    rh = cand_home.groupby("node_id").route_short_name.agg(frozenset)
    chosen = chosen_home.set_index("node_id").route_short_name
    profile = pd.Series(list(zip(chosen.reindex(rh.index), rh)), index=rh.index)
    codes, uniques = pd.factorize(profile)
    prof = pd.Series(codes, index=rh.index)
    rw = (cand_work[["node_id", "route_short_name"]].merge(lookup[["block_geoid", "node_id"]])
          .groupby("block_geoid").route_short_name.agg(frozenset))
    nbr = adj.groupby("r1").r2.agg(set)
    reach = [frozenset().union(r, *(nbr.get(x, set()) for x in r)) for _, r in uniques]

    def classify(p, w):
        wset = rw.get(w, frozenset())
        if p < 0 or not wset:
            return "E"
        ch, r = uniques[p]
        return "A" if ch in wset else "B" if r & wset else "C" if reach[p] & wset else "D"

    f = flows.assign(prof=flows.node_id.map(prof).fillna(-1).astype(int))
    pairs = f[["prof", "w_geocode"]].drop_duplicates()
    pairs["category"] = [classify(p, w) for p, w in zip(pairs.prof, pairs.w_geocode)]
    return f.merge(pairs, on=["prof", "w_geocode"]).drop(columns="prof")
