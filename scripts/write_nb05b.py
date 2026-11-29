"""Generate notebooks/05b_corridors.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb05b.py <notebook path>"""
import json
import sys
import uuid

path = sys.argv[1]
nb = json.load(open(path))
cells = []


def md(s):
    cells.append({"cell_type": "markdown", "id": uuid.uuid4().hex[:8], "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "execution_count": None, "id": uuid.uuid4().hex[:8], "metadata": {},
                  "outputs": [], "source": s.strip("\n")})


md("""
# Step 5b: commute corridors (baseline)

**Purpose:** Trace the walk from each home-end and work-end node to its chosen night stop, add the night-shift commuters onto the
edges they pass (corridors), and measure how much of each walk is poorly lit.

**Input:** step 0 network; step 4 stop choices with node weights; step 5a edge and stop lighting

**Output:** `OUT['05b_corridors']`:
- edge_flows: edge_id and the commuters passing each edge, one column per end × weight version (e.g. `home_w_total`, `work_w_pums`)
- commuter_safety: one row per end × node with its weights, path_m, poorly_lit_walk_m, data_gap_walk_m, stop_poorly_lit, exposed

**Depends on:** steps 0, 4, 5a

**Method.**
- **Paths.** Each node with a night stop in range walks the shortest network path to the network node of its chosen stop (the same
  network and stop-to-node mapping as step 4, so path lengths equal step 4's `walk_m`).
- **Corridors.** Every edge on a path receives that node's commuters; summed over all nodes this gives the night walking flow on
  each edge.
- **Safety.** For each node: metres of the walk on poorly lit edges (step 5a), metres on data-gap edges (service roads and paths
  without lighting data), and whether the chosen stop is poorly lit. A commuter is **exposed** when the walk has at least 50 m of
  poorly lit edges, about half a block; shorter stretches are mostly a few metres at a corner. Waiting time at the stop is not
  included.
- Figures use the main versions (home `w_total`, work `w_pums`); tables list every version.
""")
code("""
import sys
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

import config
from config import OUT
from src import corridors, network

HOME_W = ["w_overnight", "w_evening", "w_total"]
WORK_W = [f"w_{k}" for k in config.WORK_VERSIONS]
POOR, GAP, LIT = "#eb6834", "#bdbcb7", "#2a78d6"
RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})


def wshare(flag, w):
    # Weighted share of a boolean flag.
    return (flag * w).sum() / w.sum()
""")

md("""
## 1. Paths

Paths are traced for every node that has a night stop within 1,600 m (step 4's `no_service` nodes have no walk).
""")
code("""
nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
edges = gpd.read_parquet(OUT["00_network"]["edges"])
net = network.to_pandana(nodes, edges)
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"])
snodes = corridors.stop_nodes(net, owl_stops)
el = pd.read_parquet(OUT["05a_lighting"]["edge_lighting"])
sl = pd.read_parquet(OUT["05a_lighting"]["stop_lighting"])

flows, saf = {}, {}
for end, w in [("home", HOME_W), ("work", WORK_W)]:
    choice = pd.read_parquet(OUT["04_access"][end])
    flows[end], saf[end] = corridors.run_corridors(net, choice, w, edges, el, sl, snodes)
    saf[end]["exposed"] = saf[end].poorly_lit_walk_m >= config.EXPOSED_MIN_POORLY_LIT_M
    d = (saf[end].path_m - saf[end].walk_m).abs()
    print(f"{end}: {len(saf[end]):,} paths over {len(flows[end]):,} edges; path length vs step 4 walk_m: max difference {d.max():.2f} m")
""")

md("""
## 2. Night walking corridors on street blocks

Walk edges are too fragmented to show which streets matter: crosswalks and driveways cut a street into many short edges, and one street
can have three parallel edges (centreline and two sidewalks). Flows are therefore moved onto **street blocks**, one block being a street
between two intersections:
- **Blocks** come from the OSM drive network, with intersections within 15 m merged.
- **Matching.** Each walked edge joins the nearest block within 30 m of its midpoint that runs within 30° of it, so crosswalks, which
  are perpendicular to the street, do not join. Unmatched edges (mostly alleys, driveways and park paths) stay off the block map.
- **Block flow** = Σ (edge commuters × edge length) ÷ block length. People on both sidewalks add up, and one person walking several
  short edges along the same block is counted once.
- **Block lighting** is computed exactly as for edges in step 5a: every working lamp within 20 m of the block counts, density =
  lamps ÷ (block length + 2 × 20 m), and fewer than 1 working lamp per 100 m is poorly lit. (Snapping each lamp to its single nearest
  block was tried and dropped: at intersections it hands corner lamps to the cross street and marks short, lit blocks as dark.)
- **Priority blocks** are in the top 10% of walking flow among walked blocks and poorly lit.

Flows add both ends (home `w_total` + work `w_pums`).
""")
code("""
from shapely.geometry import LineString, box
from src import lighting

blocks = corridors.build_blocks()
ef = pd.concat([flows["home"].w_total.rename("home"), flows["work"].w_pums.rename("work")], axis=1).fillna(0)
ef["total"] = ef.home + ef.work
match = corridors.match_to_blocks(edges[edges.edge_id.isin(ef.index)], blocks)
pm = ef.total * edges.set_index("edge_id").length_m.reindex(ef.index)
print(f"{len(blocks):,} blocks (median length {blocks.length_m.median():.0f} m); walked edges matched to a block: "
      f"{ef.index.isin(match.index).mean():.0%}, carrying {pm[ef.index.isin(match.index)].sum() / pm.sum():.1%} of all person-metres walked")

boundary = gpd.read_parquet(OUT["00_network"]["boundary"])
city = boundary.union_all()
lamps = lighting.load_lamps()
outages = gpd.read_parquet(OUT["05a_lighting"]["outages"])
B = blocks.merge(lighting.block_lighting(blocks, lamps, outages, city), on="block_id")
B = B.merge(corridors.block_flows(ef, edges, match, blocks).reset_index(), on="block_id", how="left").fillna({"home": 0, "work": 0, "total": 0})
walked = B.total > 0
cut = B.total[walked].quantile(1 - config.PRIORITY_FLOW_TOP)
B["top"] = walked & (B.total >= cut)
B["priority"] = B.top & B.poorly_lit
inside = ~B.outside_city
print(f"Walked blocks: {walked.sum():,}; top 10% cut: {cut:.1f} commuters; top blocks: {B.top.sum():,}; "
      f"poorly lit: {B.poorly_lit[inside].mean():.1%} of city blocks, {B.poorly_lit[B.top].mean():.1%} of top blocks; "
      f"priority blocks: {B.priority.sum():,}")
""")
code("""
# Night routes (GTFS shapes of every route and direction with night service) for the close-ups
stop_routes = pd.read_parquet(OUT["03_service"]["stop_routes"])
trips = pd.read_csv(config.RAW / "gtfs" / "google_bus" / "trips.txt", dtype={"route_id": str, "shape_id": str, "direction_id": str})
keep = stop_routes[["route_id", "direction_id"]].drop_duplicates().astype(str)
shp_ids = trips.merge(keep, on=["route_id", "direction_id"]).shape_id.unique()
sh = pd.read_csv(config.RAW / "gtfs" / "google_bus" / "shapes.txt", dtype={"shape_id": str})
sh = sh[sh.shape_id.isin(shp_ids)].sort_values(["shape_id", "shape_pt_sequence"])
night_lines = gpd.GeoSeries([LineString(g[["shape_pt_lon", "shape_pt_lat"]].to_numpy()) for _, g in sh.groupby("shape_id")],
                            crs=config.CRS_WGS84).to_crs(config.CRS)
owl_pts = owl_stops.to_crs(config.CRS)

FLOW_BINS = [5, cut, 50, 100]
FLOW_LABELS = ["Under 5", f"5–{cut:.0f}", f"{cut:.0f}–50 (top 10%)", "50–100", "100 or more"]
WIDTH = [0.5, 0.9, 1.6, 2.4, 3.2]
HOT = {"A. Roxborough – Manayunk": (-75.2130, 40.0230), "B. Center City": (-75.1630, 39.9520),
       "C. South Broad Street: stadiums to Navy Yard": (-75.1720, 39.8990)}
HALF = 1.25 * 3280.84  # half of a 2.5 km window, in feet
hot_box = {k: box(*(lambda c: (c.x - HALF, c.y - HALF, c.x + HALF, c.y + HALF))(
    gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=config.CRS_WGS84).to_crs(config.CRS).iloc[0])) for k, (lon, lat) in HOT.items()}
""")
md("""
Figure 5E shows only the top 10% of walked blocks, the streets most night-shift commuters walk to or from a night stop. The boxes
mark the close-ups in figure 5F.
""")
code("""
top = B[B.top].sort_values("total")
cls = np.digitize(top.total, FLOW_BINS)
fig, ax = plt.subplots(figsize=(10, 9.5))
boundary.plot(ax=ax, color="#f3f2ef")
top.plot(ax=ax, color=[RAMP[i] for i in cls], linewidth=[WIDTH[i] for i in cls])
for k, bx in hot_box.items():
    gpd.GeoSeries([bx], crs=config.CRS).boundary.plot(ax=ax, color="0.15", linewidth=1)
    ax.annotate(k.split(".")[0], (bx.bounds[0], bx.bounds[3]), xytext=(2, 3), textcoords="offset points", fontsize=11, fontweight="bold")
ax.legend(handles=[Line2D([], [], color=RAMP[i], lw=WIDTH[i] + 1, label=FLOW_LABELS[i]) for i in range(2, 5)],
          title="Night-shift commuters walking the block", loc="lower right", frameon=False, fontsize=9)
ax.set_axis_off()
ax.set_title("Figure 5E. The top 10% of street blocks by night walking flow")
fig.tight_layout()
""")
md("""
**Night walking is only the last block or two.** The median walk from home to a night stop is about 200 m, and the busiest blocks
form short "combs" of side streets running into night routes rather than long corridors. Likely reason: night routes follow the
main streets closely (step 4: 93.5% of home-end commuters live within an 800 m walk of a night stop), so most people only need to
reach the nearest main street.
""")
md("""
Figure 5F zooms into the three boxes: every walked block coloured and sized by flow, night routes in dark gray, night stops as dots,
and priority blocks (top 10% of flow and poorly lit) outlined in orange.
""")
code("""
fig, axs = plt.subplots(1, 3, figsize=(18, 6.8))
for ax, (k, bx) in zip(axs, hot_box.items()):
    inb = B[B.intersects(bx)]
    inb.plot(ax=ax, color="#dcdbd7", linewidth=0.4)
    pr = inb[inb.priority]
    if len(pr):
        pr.plot(ax=ax, color=POOR, linewidth=6)
    w = inb[inb.total > 0].sort_values("total")
    c = np.digitize(w.total, FLOW_BINS)
    w.plot(ax=ax, color=[RAMP[i] for i in c], linewidth=[WIDTH[i] for i in c])
    gpd.clip(night_lines, bx).plot(ax=ax, color="0.25", linewidth=0.9)
    owl_pts[owl_pts.within(bx)].plot(ax=ax, color="0.1", markersize=6, zorder=5)
    ax.set_xlim(bx.bounds[0], bx.bounds[2]); ax.set_ylim(bx.bounds[1], bx.bounds[3]); ax.set_axis_off()
    ax.set_title(k, fontsize=11)
fig.legend(handles=[Line2D([], [], color=RAMP[i], lw=WIDTH[i] + 1, label=FLOW_LABELS[i]) for i in range(5)] +
                   [Line2D([], [], color=POOR, lw=5, label="Priority block"), Line2D([], [], color="0.25", lw=1, label="Night route"),
                    Line2D([], [], marker="o", ls="", color="0.1", ms=4, label="Night stop")],
           loc="lower center", ncol=8, frameon=False, fontsize=9)
fig.suptitle("Figure 5F. Night walking flow on street blocks in three hotspots (2.5 km × 2.5 km)")
fig.tight_layout(rect=(0, 0.05, 1, 0.97))
""")
md("""
Each hotspot has a different cause:
- **A. Roxborough–Manayunk:** the night lines run along the edges of the area, so walks from the hillside streets funnel along Ridge
  and Manayunk Avenues to a few stops. This is the long walk behind the northwest's slow access in step 4.
- **B. Center City:** many night routes and many homes and jobs, so the flow spreads over the whole grid instead of a few streets.
- **C. South Broad Street:** the night line along Broad Street ends at the stadiums, so Navy Yard workers walk the last kilometre on
  roads with almost no city lamps (the orange priority blocks).
""")
md("""
Figure 5G splits the top 10% of blocks by who walks them: mostly commuters leaving home for the night stop (home share of the flow 75%
or more), mostly workers walking from the night stop to work (25% or less), or both.
""")
code("""
share = top.home / top.total
top = top.assign(who=np.select([share >= 0.75, share <= 0.25], ["home", "work"], "both"))
WHO = {"home": ("#2a78d6", "Mostly home to stop"), "work": ("#eb6834", "Mostly stop to work"), "both": ("#c43d8f", "Both")}
fig, axs = plt.subplots(1, 3, figsize=(18, 6.8))
for ax, (k, (c, l)) in zip(axs, WHO.items()):
    boundary.plot(ax=ax, color="#f3f2ef")
    top[top.who != k].plot(ax=ax, color="#dcdbd7", linewidth=0.6)
    top[top.who == k].plot(ax=ax, color=c, linewidth=1.3)
    ax.set_axis_off()
    ax.set_title(f"{l}: {(top.who == k).sum():,} blocks ({(top.who == k).mean():.0%})", fontsize=11)
fig.suptitle("Figure 5G. Who walks the top 10% of blocks (other top blocks in light gray)")
fig.tight_layout(rect=(0, 0, 1, 0.96))
""")
md("""
**Home and work walks use different streets.** Walks from home spread over the rowhouse neighbourhoods and the Northeast (58% of the top
blocks), because night-shift workers live all over the city. Walks to work concentrate on far fewer streets (21%) in Center City,
University City, the Navy Yard and the industrial southwest, because night jobs cluster at a few hubs such as hospitals, the port and
warehouses. The streets used by both (21%) are more often main streets (about half, against 30% of the home-side blocks), where
neighbourhoods and night jobs meet.
""")
md("""
Which night routes the busiest blocks feed: each top block is assigned to the night routes of the stops its walkers use most often.
""")
code("""
# Route of each walk: the chosen route at that end; a block's walkers are those whose path edges matched the block
rt = {}
for end, w in [("home", "w_total"), ("work", "w_pums")]:
    c = pd.read_parquet(OUT["04_access"][end])
    c = c[~c.no_service].reset_index(drop=True)
    pe = corridors.path_edges(corridors.shortest_paths(net, c.node_id, c.stop_id.map(snodes)), edges)
    pe = pe.assign(block_id=pe.edge_id.map(match), route=c.route_short_name.to_numpy()[pe.path], w=c[w].to_numpy()[pe.path]).dropna(subset=["block_id"])
    rt[end] = pe.drop_duplicates(["path", "block_id"])[["block_id", "route", "w"]]
r = pd.concat(rt.values())
r = r[r.block_id.isin(B.block_id[B.top])]
r.groupby("route").w.sum().sort_values(ascending=False).head(10).round(0).astype(int).to_frame("walkers on top blocks")
""")
md("""
**The busiest feeder blocks serve a handful of routes.** Routes 42, 20 and B1 OWL lead, followed by Northeast routes (58, 56, 66, 14).
These run through the densest night-shift neighbourhoods, and B1 and L1 OWL replace the two subway lines at night. Cutting or thinning
one of them would push the most night walkers onto other streets (step 6).
""")
md("""
**Priority blocks**: in the top 10% of walking flow and poorly lit. Blocks are grouped by street and neighbourhood; `commuters` is the
highest block flow on that street, `length_m` the total priority length.
""")
code("""
nbh = gpd.read_file(config.RAW / "neighborhoods" / "philadelphia-neighborhoods.geojson").to_crs(config.CRS)
pr = B[B.priority].copy()
pr["neighbourhood"] = gpd.sjoin(gpd.GeoDataFrame(geometry=pr.geometry.interpolate(0.5, normalized=True)), nbh[["MAPNAME", "geometry"]],
                                predicate="within").MAPNAME.groupby(level=0).first()
pr["street"] = pr.name.replace({"nan": "(unnamed)"})
pt = pr.groupby(["neighbourhood", "street"]).agg(blocks=("block_id", "size"), length_m=("length_m", "sum"), commuters=("total", "max"),
                                                lamps_per_100m=("density_per_100m", "mean"))
pt.sort_values("commuters", ascending=False).head(15).round({"length_m": 0, "commuters": 0, "lamps_per_100m": 2})
""")
md("""
**Busy and dark blocks are few, and mostly on large sites.** Only 1.4% of the top 10% of blocks are poorly lit, below the 2.4% of all
city blocks: the streets people walk most are dense streets the city lights well. The 39 priority blocks sit mostly in the Navy Yard,
around Franklin Mills, at the airport and in industrial areas, where roads were built for cars and lighting is often private, so part
of this darkness may be missing data. A few are ordinary streets (Byberry Road, Frontenac Street, Knorr Street, City Avenue, Sansom
Street) where added lamps would directly reach night walkers.
""")

md("""
## 3. Poorly lit walking per commuter
""")
code("""
rows = []
for end, ws in [("home", HOME_W), ("work", WORK_W)]:
    s = saf[end]
    for w in ws:
        rows.append({"end": end, "weight": w.removeprefix("w_"), "exposed_%": 100 * wshare(s.exposed, s[w]),
                     "any_poorly_lit_%": 100 * wshare(s.poorly_lit_walk_m > 0, s[w]),
                     "stop_poorly_lit_%": 100 * wshare(s.stop_poorly_lit, s[w]),
                     "walk_poorly_lit_%": 100 * (s.poorly_lit_walk_m * s[w]).sum() / (s.path_m * s[w]).sum(),
                     "walk_data_gap_%": 100 * (s.data_gap_walk_m * s[w]).sum() / (s.path_m * s[w]).sum()})
pd.DataFrame(rows).round(1)
""")
md("""
**Walks to work are darker than walks home.** 3.5% of commuters at the home end are exposed against 8.6% at the work end (8.3–9.3%
across versions), and the poorly lit share of walking is 2.3% against 8.5%. Likely reason: homes sit mostly in the lit rowhouse grid,
while night jobs sit more often on industrial land, campuses and large sites with sparse public lighting. Poorly lit stops are rare at
both ends (about 1%).
""")
md("""
Where exposed commuters live: share of night-shift commuters (home end, `w_total`) whose walk to the night stop has at least 50 m of
poorly lit edges, by tract.
""")
code("""
tracts = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
node_tract = gpd.sjoin(nodes[["node_id", "geometry"]], tracts, predicate="within").set_index("node_id").tract_geoid
h = saf["home"].assign(t=saf["home"].node_id.map(node_tract))
g = h.assign(e=h.exposed * h.w_total).groupby("t")[["e", "w_total"]].sum()
tracts["exposed"] = tracts.tract_geoid.map(100 * g.e / g.w_total)
BREAKS, LABELS = [2, 5, 10, 20], ["Under 2%", "2–5%", "5–10%", "10–20%", "20% or more"]
fig, ax = plt.subplots(figsize=(10, 9))
has = tracts.exposed.notna()
tracts[~has].plot(ax=ax, color="#e9e8e4", edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
tracts[has].plot(ax=ax, color=[RAMP[i] for i in np.digitize(tracts.exposed[has], BREAKS)], edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(RAMP, LABELS)] + [Patch(color="#e9e8e4", label="No walk to a night stop")],
          title="Commuters exposed", loc="lower right", frameon=False, fontsize=9)
ax.set_axis_off()
ax.set_title("Figure 5H. Share of night-shift commuters with 50 m or more of poorly lit walk to their night stop")
fig.tight_layout()
""")
md("""
**Exposure sits at the city's edges:** the far Northeast, the Wissahickon side of the northwest, the southwest around Eastwick and the
Delaware riverfront in South Philadelphia. There streets are less dense, parks and industrial land interrupt the grid, and walks to
the stop are longer, so a walk is more likely to cross a dark stretch.
""")

md("""
## 4. The areas with the slowest night access

The same four areas as step 5a section 5 (defined as in step 4), now with the share of commuters exposed on their walk.
""")
code("""
home4 = pd.read_parquet(OUT["04_access"]["home"])
home4 = home4[home4.access_min.notna()].assign(t=lambda d: d.node_id.map(node_tract))
tt = tracts.set_index("tract_geoid")
gg = home4.assign(aw=home4.access_min * home4.w_total).groupby("t")[["aw", "w_total"]].sum()
tt["mean"], tt["commuters"] = gg.aw / gg.w_total, gg.w_total
pt = tt.representative_point()
tt["nbh"] = gpd.sjoin(gpd.GeoDataFrame(geometry=pt), nbh[["MAPNAME", "geometry"]], predicate="within").MAPNAME.groupby(level=0).first()
ch = gpd.GeoSeries(gpd.points_from_xy([-75.1636], [39.9524]), crs=config.CRS_WGS84).to_crs(config.CRS).iloc[0]
dx, dy = (pt.x - ch.x) / config.FT_PER_M / 1000, (pt.y - ch.y) / config.FT_PER_M / 1000
NE_NORTH = ["Somerton", "Bustleton", "Fox Chase", "Rhawnhurst", "Oxford Circle", "Lawndale", "Burholme", "Crescentville", "Pennypack Park"]
AREAS = {"Northwest": tt[(tt["mean"] >= 40) & (dx < -3) & (dy > 4)].index,
         "Northeast, north of Roosevelt Blvd": tt[tt.nbh.isin(NE_NORTH)].index,
         "Island southwest of City Hall": tt[(dx < 0) & (dy < 0) & (np.hypot(dx, dy) < 4) & (tt["mean"] >= 30) & (tt.commuters >= 5)].index,
         "Kensington": tt[tt.nbh.isin(["West Kensington", "East Kensington", "Upper Kensington", "Old Kensington"])].index}
rows = {}
for name, a in AREAS.items():
    x, m = h[h.t.isin(a)], gg.index.isin(a)
    rows[name] = {"Night access (min)": round(gg.aw[m].sum() / gg.w_total[m].sum()),
                  "Commuters exposed": f"{100 * wshare(x.exposed, x.w_total):.0f}%",
                  "Poorly lit share of walk": f"{100 * (x.poorly_lit_walk_m * x.w_total).sum() / (x.path_m * x.w_total).sum():.0f}%",
                  "At a poorly lit stop": f"{100 * wshare(x.stop_poorly_lit, x.w_total):.0f}%"}
pd.DataFrame(rows).T
""")
md("""
**Two of the three slow areas are also dark.** In the northwest and north of Roosevelt Boulevard, 9% and 7% of commuters are exposed:
long walks through less dense streets add darkness to the long wait. In the island southwest of City Hall and in Kensington almost no
one walks in the dark, so there the problem is the wait, not the walk.
""")

md("""
## 5. Save
""")
code("""
ef = pd.concat([flows["home"].add_prefix("home_"), flows["work"].add_prefix("work_")], axis=1).fillna(0).rename_axis("edge_id").reset_index()
cs = pd.concat([saf["home"].assign(end="home"), saf["work"].assign(end="work")], ignore_index=True)
ef.to_parquet(OUT["05b_corridors"]["edge_flows"])
cs.to_parquet(OUT["05b_corridors"]["commuter_safety"])
B.drop(columns=["top"]).to_parquet(OUT["05b_corridors"]["blocks"])
print(f"saved: {len(ef):,} edges, {len(cs):,} node rows")
""")

md("""
## 6. Conclusion

**Night-shift commuters walk only the last block or two to their night stop, mostly on well-lit streets; dark walks are concentrated
at the city's edges and on large work sites such as the Navy Yard, so for most commuters the problem is the wait, not the walk.**
""")
md("""
## 7. Limitations

- Commuters are assumed to take the shortest path; at night some may choose a longer but brighter route.
- Walks on alleys and driveways (about 10% of person-metres) are not on the block map.
- The lighting gaps of step 5a carry over: park, campus and private lights are missing, and wood poles without `nlumin` count as dark.
- Block flows for the route-cut scenarios are left to step 6.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
