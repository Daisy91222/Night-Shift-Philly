"""Step 5a: effective streetlight density. Depends only on the network, streetlights and 311, not on flows, so it can run early.

A lamp counts for every edge within config.LAMP_BUFFER_M, so a lamp on one side of a street lights both sidewalks, while lamps
in rear alleys (not in the walk network) count for no edge. Outages count the same way.

Effective streetlight density = (lamps × 365 − outage lamp-days) ÷ 365 ÷ (edge length + 2 × buffer),
i.e. the average number of working lamps per metre over the year; shown × 100 as "per 100 m".
"""
import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import config


def in_service_density(n_poles, outage_pole_days, length_m, days: int = 365):
    """Average working lights per metre. Arguments can be scalars or Series of equal length."""
    return (n_poles * days - outage_pole_days) / days / length_m


def load_lamps(path=config.RAW / "streetlights" / "street_poles.geojson") -> gpd.GeoDataFrame:
    """Poles with at least one luminaire: lamps = nlumin (missing → 0, capped at config.LAMP_CAP), projected to config.CRS."""
    p = gpd.read_file(path).to_crs(config.CRS)
    p["lamps"] = p[config.LIGHT_COUNT_COL].fillna(0).clip(upper=config.LAMP_CAP)
    return p.loc[p.lamps > 0, ["objectid", "type", "owner", "lamps", "geometry"]]


def load_outages(path=config.RAW / "outages_311" / f"311_light_{config.OUTAGE_WINDOW[0]}_{config.OUTAGE_WINDOW[1]}.csv"):
    """311 street-light outages: chosen categories only, 'Service Not Needed' dropped, rows without coordinates dropped."""
    o = pd.read_csv(path)
    o = o[o.service_name.isin(config.OUTAGE_SERVICE_NAMES) & ~o.status_notes.isin(config.OUTAGE_DROP_NOTES) & o.lat.notna()]
    o = o.assign(requested=pd.to_datetime(o.requested_datetime, utc=True), closed=pd.to_datetime(o.closed_datetime, utc=True))
    return gpd.GeoDataFrame(o[["service_request_id", "status", "requested", "closed"]],
                            geometry=gpd.points_from_xy(o.lon, o.lat), crs=config.CRS_WGS84).to_crs(config.CRS)


def outage_durations(outages: pd.DataFrame, window=config.OUTAGE_WINDOW) -> pd.DataFrame:
    """Outage duration (days) = closed − requested; open cases are cut at the window end; requests before the window start at the window start."""
    w0, w1 = pd.Timestamp(window[0], tz="UTC"), pd.Timestamp(window[1], tz="UTC") + pd.Timedelta(days=1)
    start, end = outages.requested.clip(lower=w0), outages.closed.fillna(w1).clip(upper=w1)
    return outages.assign(start=start, end=end, days=(end - start).dt.total_seconds() / 86400)


def dedup_outages(outages: gpd.GeoDataFrame, dist_m: float = config.OUTAGE_DEDUP_M) -> gpd.GeoDataFrame:
    """Merge reports within 15 m with overlapping times into one outage, from the earliest start to the latest end (needs start/end)."""
    o = outages.reset_index(drop=True)
    pairs = gpd.sjoin(o[["geometry"]], o[["geometry"]], predicate="dwithin", distance=config.m_to_ft(dist_m))
    i, j = pairs.index.to_numpy(), pairs.index_right.to_numpy()
    keep = (o.start.to_numpy()[i] <= o.end.to_numpy()[j]) & (o.start.to_numpy()[j] <= o.end.to_numpy()[i])
    _, o["outage_id"] = connected_components(coo_matrix((np.ones(keep.sum()), (i[keep], j[keep])), shape=(len(o), len(o))))
    g = o.groupby("outage_id")
    d = g.agg(start=("start", "min"), end=("end", "max"), n_reports=("service_request_id", "size"))
    d["days"] = (d.end - d.start).dt.total_seconds() / 86400
    return gpd.GeoDataFrame(d, geometry=g.geometry.first(), crs=o.crs).reset_index()


def _sum_within(points: gpd.GeoDataFrame, col: str, edges: gpd.GeoDataFrame, r_m: float) -> pd.Series:
    """Sum of points[col] within r_m of each edge, indexed like edges.edge_id (0 where none)."""
    j = gpd.sjoin(points[[col, "geometry"]], edges[["edge_id", "geometry"]], predicate="dwithin", distance=config.m_to_ft(r_m))
    return edges.edge_id.map(j.groupby("edge_id")[col].sum()).fillna(0)


def edge_lighting(edges: gpd.GeoDataFrame, lamps: gpd.GeoDataFrame, outages: gpd.GeoDataFrame, city,
                  r_m: float = config.LAMP_BUFFER_M, days: int = 365) -> pd.DataFrame:
    """For each edge: n_lamps, outage_lamp_days, density_per_100m, outside_city, poorly_lit, data_gap.

    Each outage is one lamp out for its duration. The pole data covers the city only (city = boundary geometry), so edges whose
    midpoint is outside it are flagged outside_city and never poorly lit. Below config.POORLY_LIT_PER_100M, service roads and
    paths are flagged data_gap (private and park lights are not in the data) and every other edge poorly_lit.
    """
    n = _sum_within(lamps, "lamps", edges, r_m)
    od = _sum_within(outages, "days", edges, r_m)
    dens = (100 * in_service_density(n, od, edges.length_m + 2 * r_m, days)).clip(lower=0)
    low = dens < config.POORLY_LIT_PER_100M
    gap = edges.highway.isin(config.LIGHT_DATA_GAP_HIGHWAY)
    out = ~edges.geometry.interpolate(0.5, normalized=True).within(city)
    return pd.DataFrame({"edge_id": edges.edge_id, "highway": edges.highway, "length_m": edges.length_m, "n_lamps": n,
                         "outage_lamp_days": od, "density_per_100m": dens, "outside_city": out,
                         "poorly_lit": low & ~gap & ~out, "data_gap": low & gap & ~out})


def stop_lighting(stops: gpd.GeoDataFrame, edges: gpd.GeoDataFrame, edge_light: pd.DataFrame, city,
                  radius_m: float = config.STOP_LIGHTING_RADIUS_M) -> pd.DataFrame:
    """Length-weighted mean effective density of the edge pieces within radius_m of each stop; poorly lit below the edge threshold.

    Stops outside the city (no pole data) are flagged outside_city and never poorly lit.
    """
    buf = gpd.GeoDataFrame(stops[["stop_id"]], geometry=stops.buffer(config.m_to_ft(radius_m)), crs=stops.crs)
    e = edges[["edge_id", "geometry"]].merge(edge_light[["edge_id", "density_per_100m"]], on="edge_id")
    pieces = gpd.overlay(e, buf, how="intersection")  # edges first, so the pieces stay lines
    pieces["w"] = pieces.length
    g = pieces.assign(dw=pieces.density_per_100m * pieces.w).groupby("stop_id")[["dw", "w"]].sum()
    out = stops[["stop_id"]].assign(density_per_100m=stops.stop_id.map(g.dw / g.w), outside_city=~stops.within(city))
    return out.assign(poorly_lit=(out.density_per_100m < config.POORLY_LIT_PER_100M) & ~out.outside_city)



def block_lighting(blocks: gpd.GeoDataFrame, lamps: gpd.GeoDataFrame, outages: gpd.GeoDataFrame, city) -> pd.DataFrame:
    """Lighting of street blocks (step 5b), computed exactly like edge_lighting (20 m buffer, same threshold), so blocks and walk
    edges share one definition. Snapping each lamp to its single nearest block was tried and dropped: at intersections it hands
    corner lamps to the cross street and marks short, lit blocks as dark."""
    b = blocks.rename(columns={"block_id": "edge_id"})
    return edge_lighting(b, lamps, outages, city).rename(columns={"edge_id": "block_id"}).drop(columns=["highway", "length_m"])
