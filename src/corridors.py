"""Step 5b: commute corridors. Written as functions so step 6 can call them for every scenario.

Each demand node walks the shortest network path to the node of its chosen stop. Corridors = commuters added onto every edge
of those paths. Safety = walking distance on poorly lit edges (and on data-gap edges) + whether the chosen stop is poorly lit
(excludes waiting time).
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

import config


def stop_nodes(net, stops) -> pd.Series:
    """Network node of each stop (the same nearest-node mapping pandana uses for POIs in step 4), indexed by stop_id."""
    return pd.Series(net.get_node_ids(stops.geometry.x, stops.geometry.y).to_numpy(), index=stops.stop_id.to_numpy())


def shortest_paths(net, origins: pd.Series, destinations: pd.Series) -> list:
    """Shortest path from each demand node to the node of its chosen stop (pandana shortest_paths; node sequences)."""
    return net.shortest_paths(origins.to_numpy(), destinations.to_numpy())


def path_edges(paths: list, edges: pd.DataFrame) -> pd.DataFrame:
    """Long table (path, edge_id) of every edge on every path. Parallel edges resolve to the shortest, as in network.to_pandana."""
    lengths = np.fromiter((len(p) for p in paths), int, len(paths))
    seq = np.concatenate(paths) if len(paths) else np.array([], int)
    last = np.cumsum(lengths) - 1
    keep = np.ones(len(seq), bool)
    keep[last[lengths > 0]] = False  # a step starts at every node except the last of each path
    u, v = seq[keep], seq[np.flatnonzero(keep) + 1]
    pid = np.repeat(np.arange(len(paths)), np.maximum(lengths - 1, 0))
    e = edges.loc[edges.u != edges.v, ["edge_id", "u", "v", "length_m"]]
    a, b = np.minimum(e.u, e.v), np.maximum(e.u, e.v)
    lookup = e.assign(a=a, b=b).sort_values("length_m").drop_duplicates(["a", "b"]).set_index(["a", "b"]).edge_id
    eid = lookup.reindex(pd.MultiIndex.from_arrays([np.minimum(u, v), np.maximum(u, v)])).to_numpy()
    return pd.DataFrame({"path": pid, "edge_id": eid})


def accumulate_edge_flows(pe: pd.DataFrame, weights: pd.DataFrame) -> pd.DataFrame:
    """Add each path's commuters (one column per weight version, rows aligned with the paths) to every edge it passes."""
    return weights.iloc[pe.path].set_axis(pe.index).assign(edge_id=pe.edge_id.to_numpy()).groupby("edge_id").sum()


def commuter_safety(pe: pd.DataFrame, edge_light: pd.DataFrame, stop_poorly_lit: pd.Series) -> pd.DataFrame:
    """Per path: walk_m (check), poorly_lit_walk_m, data_gap_walk_m and stop_poorly_lit (rows aligned with the paths)."""
    el = edge_light.set_index("edge_id")
    x = pe.join(el[["length_m", "poorly_lit", "data_gap"]], on="edge_id")
    g = x.assign(pl=x.length_m * x.poorly_lit, dg=x.length_m * x.data_gap).groupby("path")[["length_m", "pl", "dg"]].sum()
    g = g.reindex(range(len(stop_poorly_lit)), fill_value=0)
    return pd.DataFrame({"path_m": g.length_m.to_numpy(), "poorly_lit_walk_m": g.pl.to_numpy(), "data_gap_walk_m": g.dg.to_numpy(),
                         "stop_poorly_lit": stop_poorly_lit.to_numpy()})


def run_corridors(net, choice: pd.DataFrame, weight_cols: list, edges: pd.DataFrame,
                  edge_light: pd.DataFrame, stop_light: pd.DataFrame, snodes: pd.Series):
    """Full step 5b pipeline for one end; returns (edge_flows, commuter_safety).

    choice: one row per demand node with node_id, stop_id, no_service and the weight columns (step 4 output); no_service nodes
    are skipped. snodes: stop_id → network node (stop_nodes). edge_flows: one row per edge used, one column per weight.
    commuter_safety: node_id, weights, path_m, poorly_lit_walk_m, data_gap_walk_m, stop_poorly_lit.
    """
    c = choice[~choice.no_service].reset_index(drop=True)
    paths = shortest_paths(net, c.node_id, c.stop_id.map(snodes))
    pe = path_edges(paths, edges)
    flows = accumulate_edge_flows(pe, c[weight_cols])
    spl = c.stop_id.map(stop_light.set_index("stop_id").poorly_lit).fillna(False).astype(bool)
    safety = pd.concat([c[["node_id", "stop_id", "walk_m"] + weight_cols], commuter_safety(pe, edge_light, spl)], axis=1)
    return flows, safety


def build_blocks(path=config.RAW / "osm" / "philly_drive.graphml") -> gpd.GeoDataFrame:
    """Street blocks from the OSM drive network: intersections within config.BLOCK_MERGE_M merged, made undirected; one edge = one
    block (a street between two intersections). Returns block_id, name, highway, length_m, geometry (config.CRS)."""
    import osmnx as ox
    G = ox.project_graph(ox.load_graphml(path), to_crs=config.CRS)
    G = ox.simplification.consolidate_intersections(G, tolerance=config.m_to_ft(config.BLOCK_MERGE_M), dead_ends=True)
    e = ox.graph_to_gdfs(ox.convert.to_undirected(G), nodes=False).reset_index(drop=True)
    return gpd.GeoDataFrame({"block_id": np.arange(len(e)), "name": e["name"].astype(str), "highway": e["highway"].astype(str),
                             "length_m": e.length / config.FT_PER_M}, geometry=e.geometry.to_numpy(), crs=config.CRS)


def match_to_blocks(edges: gpd.GeoDataFrame, blocks: gpd.GeoDataFrame, max_m: float = config.BLOCK_MATCH_M,
                    max_deg: float = config.BLOCK_MATCH_MAX_DEG) -> pd.Series:
    """For each walk edge: the nearest block within max_m of the edge midpoint whose direction there is within max_deg of the
    edge's own direction (edge_id → block_id; unmatched edges are left out)."""
    mid = gpd.GeoDataFrame({"edge_id": edges.edge_id.to_numpy()}, geometry=edges.geometry.interpolate(0.5, normalized=True).to_numpy(),
                           crs=edges.crs)
    p = gpd.sjoin(mid, blocks[["block_id", "geometry"]], predicate="dwithin", distance=config.m_to_ft(max_m))
    eg = edges.geometry.to_numpy()[p.index.to_numpy()]
    bg = blocks.geometry.to_numpy()[p.index_right.to_numpy()]
    pt = p.geometry.to_numpy()
    a = shapely.get_coordinates(shapely.get_point(eg, -1)) - shapely.get_coordinates(shapely.get_point(eg, 0))
    d = shapely.line_locate_point(bg, pt)
    b = shapely.get_coordinates(shapely.line_interpolate_point(bg, d + 3)) - shapely.get_coordinates(shapely.line_interpolate_point(bg, d - 3))
    cos = np.abs((a * b).sum(1)) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-9)
    p = p.assign(dist=shapely.distance(pt, bg))[cos >= np.cos(np.radians(max_deg))]
    return p.sort_values("dist").drop_duplicates("edge_id").set_index("edge_id").block_id


def block_flows(edge_flows: pd.DataFrame, edges: pd.DataFrame, match: pd.Series, blocks: pd.DataFrame) -> pd.DataFrame:
    """Block flow = sum of (edge commuters × edge length) over the walk edges matched to the block ÷ block length, per flow column.
    Both sidewalks of a street add up, and one person walking several short edges along the block is not counted twice."""
    ln = edges.set_index("edge_id").length_m.reindex(edge_flows.index)
    pm = edge_flows.mul(ln, axis=0).assign(block_id=match.reindex(edge_flows.index).to_numpy()).dropna(subset=["block_id"])
    pm = pm.groupby("block_id").sum()
    return pm.div(blocks.set_index("block_id").length_m.reindex(pm.index), axis=0)
