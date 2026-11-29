"""Steps 0 and 2: the walk network, and block → node allocation.

Network distances are in metres (OSMnx edge `length`); geometric operations run in EPSG:2272 (feet).
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import osmnx as ox
import pandana
import pandas as pd

import config


def city_boundary() -> gpd.GeoDataFrame:
    """Philadelphia city boundary (TIGER 2024 place), projected to config.CRS."""
    places = gpd.read_file(config.RAW / "boundaries" / f"tl_2024_{config.STATE_FIPS}_place.zip")
    return places.loc[places.GEOID == config.PLACE_GEOID, ["GEOID", "NAME", "geometry"]].to_crs(config.CRS)


def build_walk_network(path: Path = config.RAW / "osm" / "philly_walk.graphml"):
    """Read the OSM walk-network snapshot, keep the largest connected component, make it undirected, and return (nodes, edges) in config.CRS.

    nodes: node_id, x, y (feet), geometry.
    edges: edge_id, u, v, length_m (metres), highway, name, geometry; one edge per street segment, no direction.
    """
    G = ox.truncate.largest_component(ox.load_graphml(path))
    G = ox.convert.to_undirected(ox.project_graph(G, to_crs=config.CRS))
    nodes, edges = ox.graph_to_gdfs(G)
    nodes = nodes.reset_index().rename(columns={"osmid": "node_id"})[["node_id", "x", "y", "geometry"]]
    edges = edges.reset_index().rename(columns={"length": "length_m"})
    edges[["highway", "name"]] = edges[["highway", "name"]].astype(str)  # some OSM values are lists; store as strings
    edges.insert(0, "edge_id", np.arange(len(edges)))
    return nodes, edges[["edge_id", "u", "v", "length_m", "highway", "name", "geometry"]]


def to_pandana(nodes: gpd.GeoDataFrame, edges: gpd.GeoDataFrame) -> pandana.Network:
    """Build a two-way pandana.Network weighted by length_m (metres); keep the shortest of parallel edges. Rebuilt from parquet on every run."""
    e = edges.loc[edges.u != edges.v, ["u", "v", "length_m"]].copy()
    e[["u", "v"]] = np.sort(e[["u", "v"]].to_numpy(), axis=1)
    e = e.groupby(["u", "v"], as_index=False).length_m.min()
    n = nodes.set_index("node_id")
    return pandana.Network(n.x, n.y, e.u, e.v, e[["length_m"]], twoway=True)


def block_node_lookup(blocks: gpd.GeoDataFrame, nodes: gpd.GeoDataFrame,
                      buffer_m: float = config.BLOCK_NODE_BUFFER_M) -> pd.DataFrame:
    """Block → node lookup table, one row per (block_geoid, node_id, share, fallback).

    1. Buffer each block polygon by buffer_m (converted to feet) and take the nodes inside;
    2. within a block, share = 1 / number of nodes;
    3. blocks with no node even after buffering: centroid → nearest node, share = 1, fallback = True.
    Shared by the home end and the work end.
    """
    buf = blocks[["block_geoid", "geometry"]].assign(geometry=blocks.buffer(config.m_to_ft(buffer_m)))
    hit = gpd.sjoin(nodes[["node_id", "geometry"]], buf, predicate="within")[["block_geoid", "node_id"]]
    miss = blocks[~blocks.block_geoid.isin(hit.block_geoid)]
    near = gpd.sjoin_nearest(gpd.GeoDataFrame(miss[["block_geoid"]], geometry=miss.centroid),
                             nodes[["node_id", "geometry"]])
    near = near.drop_duplicates("block_geoid")[["block_geoid", "node_id"]]
    lookup = pd.concat([hit.assign(fallback=False), near.assign(fallback=True)], ignore_index=True)
    lookup["share"] = 1 / lookup.groupby("block_geoid").node_id.transform("size")
    return lookup


def tract_to_blocks(tract_counts: pd.DataFrame, block_pop: pd.DataFrame,
                    value_cols: list[str]) -> pd.DataFrame:
    """Split tract counts to blocks in proportion to 2020 population.

    block_pop needs block_geoid, tract_geoid and pop. block_value = tract_value × block_pop / tract_pop;
    zero-population blocks get 0; values in zero-population tracts are lost, which the conservation check catches.
    """
    b = block_pop[["block_geoid", "tract_geoid", "pop"]].merge(tract_counts[["tract_geoid", *value_cols]],
                                                                on="tract_geoid")
    share = (b["pop"] / b.groupby("tract_geoid")["pop"].transform("sum")).fillna(0)
    b[value_cols] = b[value_cols].mul(share, axis=0)
    return b[["block_geoid", *value_cols]]


def blocks_to_nodes(block_values: pd.DataFrame, lookup: pd.DataFrame,
                    value_cols: list[str]) -> pd.DataFrame:
    """Split block values evenly to nodes via block_node_lookup and sum by node (one intersection can be shared by several blocks)."""
    m = lookup.merge(block_values[["block_geoid", *value_cols]], on="block_geoid")
    m[value_cols] = m[value_cols].mul(m.share, axis=0)
    return m.groupby("node_id", as_index=False)[value_cols].sum()


def work_weights(lodes: pd.DataFrame, shares: pd.Series) -> pd.Series:
    """Work-end night-shift workers per block = Σₖ LODES CNSk jobs × shares[k].

    shares is indexed by "CNS01"…; only the industries in it are counted. Step 6c passes alternative shares (ATUS, original 3 sectors, etc.).
    """
    return lodes[shares.index] @ shares
