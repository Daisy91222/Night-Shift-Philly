"""Generate notebooks/04_access.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb04.py <notebook path>"""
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
# Step 4: access (baseline)

**Purpose:** For each home-end and work-end node: which night stop and route it uses, its walk time and schedule delay; how many
night-shift commuters have no night stop nearby; day vs night coverage; and where the street grid makes stops hard to reach.

**Input:** step 0 network; step 2 home and work nodes; step 3 stop × route table, night stops and day stops

**Output:** `OUT['04_access']`:
- home, work: one row per node with its weights, chosen stop and route, walk_m, walk_min, delay_min, access_min, no_service, coverage
  flags and detour ratio
- candidates_home, candidates_work: every candidate stop × route per node (for step 04b)
- coverage: share of night-shift commuters within 800 m of a day stop and of a night stop, by end and weight version

**Depends on:** steps 0, 2, 3

**Method.** Each node takes its 3 nearest night stops within 1,600 m of network walking distance, expands them to every route serving
them, and picks the stop × route with the lowest cost = walk minutes (1.3 m/s) + 0.5 × headway. Headways are not capped. Nodes with no
night stop within 1,600 m are `no_service`, not given a time. The choice depends only on the node, so it is computed once per end; the
weights only matter when results are added up. Figures use the main work-end version (pums); tables list all four.
""")
code("""
import sys
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import geopandas as gpd
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

import config
from config import OUT
from src import access, network

HOME_W = ["w_overnight", "w_evening", "w_total"]
WORK_W = [f"w_{k}" for k in config.WORK_VERSIONS]
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})


def wshare(flag, w):
    \"\"\"Weighted share of a boolean flag.\"\"\"
    return (flag * w).sum() / w.sum()


def wmedian(x, w):
    \"\"\"Weighted median, ignoring NaN.\"\"\"
    ok = x.notna() & (w > 0)
    x, w = x[ok].to_numpy(), w[ok].to_numpy()
    o = np.argsort(x)
    return x[o][np.searchsorted(np.cumsum(w[o]), w.sum() / 2)]
""")
md("""
## 1. Load network, stops and commuters

The pandana network is rebuilt from the step 0 parquet files (edge weights in metres) and precomputed up to the 1,600 m search radius.
""")
code("""
nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
edges = gpd.read_parquet(OUT["00_network"]["edges"])
net = network.to_pandana(nodes, edges)
net.precompute(config.SEARCH_RADIUS_M)

stop_routes = pd.read_parquet(OUT["03_service"]["stop_routes"])
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"])
day_stops = gpd.read_parquet(OUT["03_service"]["day_stops"])
home = pd.read_parquet(OUT["02_place"]["home_nodes"]).set_index("node_id")
work = pd.read_parquet(OUT["02_place"]["work_nodes"]).set_index("node_id")
print(f"{len(nodes):,} network nodes; {len(owl_stops):,} night stops, {len(day_stops):,} day stops; "
      f"{len(home):,} home nodes ({home.w_total.sum():,.0f} commuters), {len(work):,} work nodes ({work.w_pums.sum():,.0f} workers)")
""")
md("""
## 2. Stop and route choice
""")
code("""
res, cands = {}, {}
for end, demand in [("home", home), ("work", work)]:
    chosen, cands[end] = access.run_access(net, demand.index, stop_routes, owl_stops)
    res[end] = demand.join(chosen.set_index("node_id"))

rows = []
for end, w in [("home", "w_total"), ("work", "w_pums")]:
    r = res[end][~res[end].no_service]
    rows.append({"end": end, "weight": w, "median_access_min": wmedian(r.access_min, r[w]),
                 "median_walk_min": wmedian(r.walk_min, r[w]), "median_delay_min": wmedian(r.delay_min, r[w]),
                 "delay_share_of_access_%": 100 * (r.delay_min * r[w]).sum() / (r.access_min * r[w]).sum()})
pd.DataFrame(rows).round(1)
""")
md("""
Which routes the commuters choose (home end, commuter-weighted share of those with service):
""")
code("""
r = res["home"][~res["home"].no_service]
(r.groupby("route_short_name").w_total.sum() / r.w_total.sum() * 100).sort_values(ascending=False).head(10).round(1) \\
    .rename("share_of_home_commuters_%").to_frame()
""")
md("""
## 3. Commuters without a night stop nearby

Nodes with no night stop within 1,600 m of walking distance. Shares are of all night-shift commuters (home end) or workers (work end)
in each weight version.
""")
code("""
ns = pd.DataFrame([{"end": end, "weight": w, "commuters": res[end][w].sum(),
                    "no_service": res[end].loc[res[end].no_service, w].sum(),
                    "no_service_%": 100 * wshare(res[end].no_service, res[end][w])}
                   for end, ws in [("home", HOME_W), ("work", WORK_W)] for w in ws])
ns[["end", "weight", "no_service_%"]].assign(weight=ns.weight.str.removeprefix("w_")).round(1)
""")
md("""
## 4. Coverage: day vs night

Share of night-shift commuters with a stop within 800 m of network walking distance, using day stops (step 3: ≥ 3 trips of one route
in 10:00–14:59) and night stops.
""")
code("""
for end in ["home", "work"]:
    idx = res[end].index
    res[end]["day_800"] = access.coverage(net, idx, day_stops, category="day").to_numpy()
    res[end]["night_800"] = access.coverage(net, idx, owl_stops, category="night").to_numpy()

cov = pd.DataFrame([{"end": end, "weight": w, "day_%": 100 * wshare(res[end].day_800, res[end][w]),
                     "night_%": 100 * wshare(res[end].night_800, res[end][w])}
                    for end, ws in [("home", HOME_W), ("work", WORK_W)] for w in ws])
cov["gap_points"] = cov["day_%"] - cov["night_%"]
cov.assign(weight=cov.weight.str.removeprefix("w_")).round(1)
""")
md("""
## 5. Detour ratio

How much longer the walk to the stop is than the straight line (walk ÷ straight line). 1.5× or more counts as a detour.
Commuters within 100 m of their stop are left out.
""")
code("""
xy = nodes.set_index("node_id")[["x", "y"]]
sxy = owl_stops.set_index("stop_id").geometry
for end in ["home", "work"]:
    r = res[end]
    served = r.stop_id.notna()
    sx, sy = sxy.x.reindex(r.stop_id).to_numpy(), sxy.y.reindex(r.stop_id).to_numpy()
    euclid_m = np.hypot(xy.x.reindex(r.index).to_numpy() - sx, xy.y.reindex(r.index).to_numpy() - sy) / config.FT_PER_M
    r["euclid_m"] = np.where(served, euclid_m, np.nan)
    r["detour"] = access.detour_ratio(r.walk_m, r.euclid_m)
    r["detour_hotspot"] = r.detour >= config.DETOUR_HOTSPOT_RATIO

BANDS, NAMES = [1.25, 1.5, 2], ["Under 1.25×", "1.25–1.5×", "1.5–2×", "2× or more"]
SEG = ["#d6d5d0", "#b6b5af", "#5f9be0", "#143c70"]  # gray = fine, blue = detour
fig, ax = plt.subplots(figsize=(9, 2.4))
for yi, (end, w, label) in enumerate([("work", "w_pums", "Work end"), ("home", "w_total", "Home end")]):
    r = res[end][res[end].detour.notna()]
    shares = r.groupby(np.digitize(r.detour, BANDS))[w].sum().reindex(range(4), fill_value=0) / r[w].sum() * 100
    left = 0
    for i, v in shares.items():
        ax.barh(yi, v, 0.6, left=left, color=SEG[i], ec="white", lw=1.5)
        if v >= 5:
            ax.text(left + v / 2, yi, f"{v:.0f}%", ha="center", va="center", fontsize=9, color="white" if i == 3 else "0.1")
        left += v
    ax.text(101, yi, f"{shares[2:].sum():.1f}% walk 1.5× or more", va="center", fontsize=9, color="#143c70")
ax.set_yticks([0, 1], ["Work end", "Home end"])
ax.set_xlim(0, 100)
ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
ax.legend(handles=[Patch(color=c, label=n) for c, n in zip(SEG, NAMES)], ncol=4, frameon=False, loc="lower center",
          bbox_to_anchor=(0.5, 1.0), fontsize=9)
ax.set_title("Walk to the stop compared with the straight line", pad=28)
fig.tight_layout()
""")
md("""
## 6. Figures

**Figures 4A-1 and 4A-2.** Commuter-weighted mean access time (walk + schedule delay) by tract, where night-shift commuters live
(4A-1) and where they work (4A-2, pums). Gray tracts: no night stop within 1,600 m. The outlined areas are described below each map.
""")
code("""
tracts = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
nbh = gpd.read_file(config.RAW / "neighborhoods" / "philadelphia-neighborhoods.geojson").to_crs(config.CRS)
node_tract = gpd.sjoin(nodes[["node_id", "geometry"]], tracts, predicate="within").set_index("node_id").tract_geoid
city_hall = gpd.GeoSeries(gpd.points_from_xy([-75.1636], [39.9524]), crs=config.CRS_WGS84).to_crs(config.CRS).iloc[0]
CENTER_CITY = ["Logan Square", "Rittenhouse", "Center City East", "Society Hill", "Old City", "Chinatown", "Fitler Square"]
RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]
BREAKS = [15, 20, 30, 40]
LABELS = ["Under 15 min", "15–20", "20–30", "30–40", "40 min or more"]


def tract_table(end, w):
    \"\"\"Per tract: commuter-weighted mean access time, commuters, OpenDataPhilly neighbourhood and position from City Hall (km).\"\"\"
    r = res[end][res[end].access_min.notna()]
    r = r.assign(t=node_tract, aw=r.access_min * r[w])
    g = r.groupby("t")[["aw", w]].sum()
    t = tracts.set_index("tract_geoid").assign(mean=g.aw / g[w], commuters=g[w])
    pt = t.representative_point()
    t["nbh"] = gpd.sjoin(gpd.GeoDataFrame(geometry=pt), nbh[["MAPNAME", "geometry"]], predicate="within") \\
        .MAPNAME.groupby(level=0).first()
    t["dx_km"], t["dy_km"] = (pt.x - city_hall.x) / config.FT_PER_M / 1000, (pt.y - city_hall.y) / config.FT_PER_M / 1000
    t["dist_km"] = np.hypot(t.dx_km, t.dy_km)
    return t


def area_stats(end, w, area):
    \"\"\"Commuter-weighted walk, schedule delay and access minutes over the nodes of a set of tracts.\"\"\"
    r = res[end][res[end].access_min.notna() & res[end].index.map(node_tract).isin(area.index)]
    return pd.Series({"tracts": len(area), "commuters": r[w].sum(),
                      **{c: (r[c] * r[w]).sum() / r[w].sum() for c in ["walk_min", "delay_min", "access_min"]}})


def access_map(t, title, notes):
    \"\"\"Tract map of mean access time; notes = [(tracts, text, text position in axes fraction)], each outlined with a callout.\"\"\"
    fig, ax = plt.subplots(figsize=(11, 8.5))
    m = t["mean"]
    t.plot(ax=ax, color=[RAMP[i] if np.isfinite(v) else "#e9e8e4" for i, v in zip(np.digitize(m.fillna(0), BREAKS), m)],
           edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
    xmin, ymin, xmax, ymax = t.total_bounds
    ax.set_xlim(xmin - 0.45 * (xmax - xmin), xmax + 0.45 * (xmax - xmin))
    for area, text, pos in notes:
        shape = area.geometry.union_all()
        gpd.GeoSeries([shape], crs=config.CRS).boundary.plot(ax=ax, color="0.1", linewidth=1.6)
        anchor = shape.representative_point()
        ax.annotate(text, xy=(anchor.x, anchor.y), xytext=pos, textcoords="axes fraction", ha="left", va="center", fontsize=9.5,
                    color="0.1", arrowprops=dict(arrowstyle="-", color="0.3", lw=0.9, shrinkA=2, shrinkB=0))
    ax.plot(city_hall.x, city_hall.y, marker="*", ms=11, color="white", mec="0.1", mew=1)
    ax.annotate("City Hall", (city_hall.x, city_hall.y), xytext=(8, 6), textcoords="offset points", fontsize=8.5, color="0.1")
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(RAMP, LABELS)] + [Patch(color="#e9e8e4", label="No night stop nearby")],
              title="Mean access time", loc="lower right", frameon=False, fontsize=9)
    ax.set_axis_off()
    ax.set_title(title)
    fig.tight_layout()
""")
code("""
th = tract_table("home", "w_total")
areas_h = {"Northwest cluster": th[(th["mean"] >= 40) & (th.dx_km < -3) & (th.dy_km > 4)],
           "Center City": th[th.nbh.isin(CENTER_CITY)],
           "Southwest island": th[(th.dx_km < 0) & (th.dy_km < 0) & (th.dist_km < 4) & (th["mean"] >= 30) & (th.commuters >= 5)],
           "Southeast of City Hall": th[(th.dx_km >= 0) & (th.dy_km < 0) & (th.dist_km < 4) & th["mean"].notna()]}
stats_h = pd.DataFrame({k: area_stats("home", "w_total", a) for k, a in areas_h.items()}).T
nw, cc, isl, se = (stats_h.loc[k] for k in areas_h)
access_map(th, "Night access time where night-shift commuters live (walk + schedule delay)", [
    (areas_h["Northwest cluster"],
     f"Longer time: {nw.access_min / cc.access_min:.1f} times the Center City average ({cc.access_min:.0f} min)\\n"
     f"Farther stop: {nw.walk_min:.0f} min walk on average (Center City {cc.walk_min:.0f} min)", (0.02, 0.86)),
    (areas_h["Southwest island"],
     f"Isolated part near Center City\\n{isl.tracts:.0f} tracts averaging {isl.access_min:.0f} min (up to {areas_h['Southwest island']['mean'].max():.0f})\\n"
     f"{isl.access_min / se.access_min:.1f} times the area southeast of City Hall ({se.access_min:.0f} min)", (0.6, 0.42))])
""")
md("""
Outlined areas. **Northwest:** every tract at 40 minutes or more in Roxborough, Manayunk, Mount Airy, Andorra, Chestnut Hill and
Wissahickon, compared with Center City (Logan Square, Rittenhouse, Center City East, Society Hill, Old City, Chinatown and Fitler
Square). The northwest is slow for two reasons at once: its night routes run rarely, and its stops are far away (about a 12-minute walk
on average, against 2 minutes in Center City). **Southwest of City Hall:** tracts within 4 km of City Hall to the southwest with a mean
of 30 minutes or more (Graduate Hospital, Point Breeze, Grays Ferry, Newbold and the edge of Rittenhouse and Fitler Square), compared
with all tracts within 4 km to the southeast. This island is not about distance: stops there are as close as southeast of City Hall,
but the night routes nearby run less often, so the schedule delay is about twice as long.
""")
code("""
stats_h.round(1)
""")
code("""
tw = tract_table("work", "w_pums")
areas_w = {"Northwest cluster": tw[(tw["mean"] >= 40) & (tw.dx_km < -3) & (tw.dy_km > 4)],
           "Airport": tw[(tw["mean"] >= 40) & (tw.dy_km < -4)],
           "Center City": tw[tw.nbh.isin(CENTER_CITY)]}
stats_w = pd.DataFrame({k: area_stats("work", "w_pums", a) for k, a in areas_w.items()}).T
nw, ap, cc = (stats_w.loc[k] for k in areas_w)
access_map(tw, "Night access time where night-shift workers work (walk + schedule delay)", [
    (areas_w["Northwest cluster"],
     f"Longer time: {nw.access_min / cc.access_min:.1f} times the Center City average ({cc.access_min:.0f} min)\\n"
     f"Farther stop: {nw.walk_min:.0f} min walk on average (Center City {cc.walk_min:.0f} min)", (0.02, 0.86)),
    (areas_w["Airport"],
     f"Airport area: {ap.commuters:,.0f} night-shift workers in one tract\\n"
     f"{ap.access_min:.0f} min on average, {ap.access_min / cc.access_min:.1f} times Center City", (0.55, 0.32))])
""")
md("""
Outlined areas. **Northwest:** the same neighbourhoods as at the home end; night-shift workplaces there are even slower to reach.
**Airport:** the tract with mean access of 40 minutes or more more than 4 km south of City Hall is tract 9809.01, which covers
Philadelphia International Airport (two thirds of its 20,478 jobs are in transportation and warehousing). It holds about 2.5% of all
work-end night-shift workers in one place, and they face a long walk as well as a long wait.
""")
code("""
stats_w.round(1)
""")
md("""
**Figure 4B.** Share of night-shift commuters within an 800 m walk of a stop, day stops vs night stops.
""")
code("""
c = cov[cov.weight.isin(["w_total", "w_pums"])].set_index("end")
fig, ax = plt.subplots(figsize=(6.5, 3.8))
x = np.arange(2)
for dx, col, color, label in [(-0.19, "day_%", "#bdbcb7", "Day stops"), (0.19, "night_%", "#2a78d6", "Night stops")]:
    v = c.loc[["home", "work"], col]
    ax.bar(x + dx, v, 0.36, color=color, label=label)
    for xi, vi in zip(x + dx, v):
        ax.text(xi, vi + 1, f"{vi:.0f}%", ha="center", va="bottom", fontsize=9)
ax.set_xticks(x, ["Home end", "Work end"])
ax.set_yticks([])
ax.spines["left"].set_visible(False)
ax.set_ylim(0, 115)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.02), ncol=2)
ax.set_title("Night-shift commuters within 800 m of a stop", pad=22)
fig.tight_layout()
""")
md("""
**Figure 4C.** Detour hotspots: share of night-shift commuters in each hexagon (about 800 m across) whose walk to the chosen stop is
at least 1.5 times the straight line. Only hexagons with commuters whose stop is over 100 m away are drawn.
""")
code("""
xmin, ymin, xmax, ymax = tracts.total_bounds
grid = dict(gridsize=int((xmax - xmin) / config.m_to_ft(800)), extent=(xmin, xmax, ymin, ymax), reduce_C_function=np.sum)
SHARE_RAMP, SHARE_BREAKS = ["#d6e6f8", "#8db5e8", "#2a78d6", "#143c70"], [0.1, 0.25, 0.5]
SHARE_LABELS = ["Under 10%", "10–25%", "25–50%", "50% or more"]
fig, axes = plt.subplots(1, 2, figsize=(14, 8))
for ax, (end, w, title) in zip(axes, [("home", "w_total", "Home end"), ("work", "w_pums", "Work end")]):
    r = res[end][res[end].detour.notna() & (res[end][w] > 0)]
    px, py = xy.x.reindex(r.index), xy.y.reindex(r.index)
    den = plt.figure().add_subplot().hexbin(px, py, C=r[w], **grid)
    plt.close(den.figure)
    hb = ax.hexbin(px, py, C=r[w] * r.detour_hotspot, linewidths=0.2, edgecolors="white", **grid)
    share = hb.get_array() / den.get_array()
    hb.set_array(None)
    hb.set_facecolor([SHARE_RAMP[i] for i in np.digitize(share, SHARE_BREAKS)])
    tracts.dissolve().boundary.plot(ax=ax, color="0.6", linewidth=0.8)
    ax.set_axis_off()
    ax.set_title(title)
axes[1].legend(handles=[Patch(color=c, label=l) for c, l in zip(SHARE_RAMP, SHARE_LABELS)],
               title="Walk ≥ 1.5 × straight line", loc="lower right", frameon=False, fontsize=9)
fig.suptitle("Detour hotspots: where the street grid makes night stops hard to reach", fontsize=13)
fig.tight_layout(rect=(0, 0, 1, 0.95));
""")
md("""
## 7. Validation

`access_min` is never negative; the chosen walk distances of 20 random served nodes match networkx shortest paths on the same network
(stops attached to their nearest node, as pandana does).
""")
code("""
for end in ["home", "work"]:
    assert (res[end].access_min.dropna() >= 0).all()
    assert res[end].no_service.eq(res[end].access_min.isna()).all()

G = nx.Graph()
e = edges.loc[edges.u != edges.v, ["u", "v", "length_m"]].sort_values("length_m").drop_duplicates(["u", "v"])
G.add_weighted_edges_from(e.itertuples(index=False), weight="length_m")
stop_node = pd.Series(net.get_node_ids(owl_stops.geometry.x, owl_stops.geometry.y).to_numpy(), index=owl_stops.stop_id)
sample = res["home"][~res["home"].no_service].sample(20, random_state=1)
nx_m = [nx.shortest_path_length(G, n, stop_node[s], weight="length_m") for n, s in zip(sample.index, sample.stop_id)]
gap = np.abs(np.array(nx_m) - sample.walk_m.to_numpy())
print(f"networkx vs pandana, 20 nodes: largest difference {gap.max():.2f} m")
assert gap.max() < 1
""")
md("""
## 8. Save
""")
code("""
res["home"].reset_index().to_parquet(OUT["04_access"]["home"])
res["work"].reset_index().to_parquet(OUT["04_access"]["work"])
cands["home"].to_parquet(OUT["04_access"]["candidates_home"])
cands["work"].to_parquet(OUT["04_access"]["candidates_work"])
cov.merge(ns, on=["end", "weight"]).to_csv(OUT["04_access"]["coverage"], index=False)
for f in OUT["04_access"].values():
    print(f.name, f"{f.stat().st_size / 1e6:.1f} MB")
""")

md("""
## 9. Summary

**Waiting for the bus, not walking, is the cost (section 2).** For the median night-shift commuter with a night stop nearby, getting
onto a night route costs 23.6 minutes at the home end and 18.3 minutes at the work end. Almost all of it is schedule delay (half the
headway): the median walk is only 2.4 and 1.7 minutes, and delay makes up 87% of the total. Night access is limited by how often the
buses run, not by how far the stops are.

**Few commuters have no night stop at all (section 3).** 2.1% of home-end commuters (about 1,100 people) and 4.5% of work-end workers
(about 2,100) have no night stop within a 1,600 m walk. Without health care, the work-end share rises to 6.0%: non-hospital night
jobs sit more often away from night routes.

**Night coverage is a little below day coverage (section 4).** 93.5% of home-end commuters live within an 800 m walk of a night stop,
against 99.5% for day stops; at the work end the shares are 89.2% and 97.1%. The gap of 6–8 points is small next to the gap in
frequency: night stops are nearby, but their buses come every 50 minutes instead of every 18 (step 3).

**Where access is worst (figures 4A-1 and 4A-2).** Overall, access time is shortest along Broad Street and Market Street and grows
away from them. The gradient is clear at the work end; at the home end, access time changes more gently across the city. In the
Northeast, the side north of Roosevelt Boulevard is slower than
the rest of the city at both ends: 35 minutes at the home end and 34 at the work end, against 24 and 21 elsewhere in the city. Within this pattern, three places stand
out. Where night-shift commuters live, access is slowest in the northwest: 11 tracts
in Roxborough, Manayunk, Mount Airy, Andorra, Chestnut Hill and Wissahickon all take 40 minutes or more (up to 56), 2.3 times the
Center City average of 21 minutes. There both problems add up: the night routes run rarely and the stops are far, about a 12-minute
walk against 2 minutes in Center City. Close to Center City, 13 tracts southwest of City Hall (Graduate Hospital, Point Breeze, Grays
Ferry, Newbold) form an island averaging 34 minutes, 1.8 times the 19 minutes southeast of City Hall: their stops are just as close,
but the night routes there run less often. Where night-shift workers work, the same northwest neighbourhoods are slowest (52 minutes,
3.1 times Center City's 17), and the airport tract stands out: about 1,200 night-shift workers in one place with a mean of 48 minutes.

**Detours are rare (section 5, figure 4C).** The median walk is only 11% (home) and 15% (work) longer than the straight line. 3.8% of
home-end commuters and 8.4% of work-end workers walk at least 1.5 times the straight line; the hexagons where this is common are
scattered, with the largest clusters at the work end in the far Northeast and the southwest corner of the city.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
