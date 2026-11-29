"""Generate notebooks/06_scenarios.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb06.py <notebook path>"""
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
# Step 6: service scenarios

**Purpose:** Steps 4 and 5b showed that for most night-shift commuters the cost of night transit is the wait, not the walk. This step
asks how much that wait changes when night service is cut or improved, and who is hit or helped.

**Input:** step 0 network; step 2 nodes and block → node lookup; step 3 stop × route table and stops; step 4 node weights; step 5a
lighting; step 5b street blocks; LODES OD (for step 4b connectivity)

**Output:** `OUT['06_scenarios']`:
- results: one row per scenario × end × node, with the scenario's choice, walk, delay, access, lighting and the change from baseline
- summary: one row per scenario × end × weight version
- tracts: one row per scenario × end × tract (commuter-weighted change and affected shares, for step 6b)

**Depends on:** steps 0, 2, 3, 4, 4b, 5a, 5b

**Method.** A scenario only changes the stop × route table (which routes serve each stop and how often). Steps 4 (stop and route
choice), 5b (walk paths and lighting) and 4b (connectivity) are then re-run with the same functions, and every node is compared with
its baseline. The model spreads trips evenly over the night window, so a scenario changes the average wait, not specific departures. Every node
keeps its baseline candidate stops (its 3 nearest night stops) in every scenario and only re-chooses among the routes still serving
them; a node whose candidate stops all lose service searches the nearest live stops again. This keeps scenarios comparable: removing
a route can only make a commuter slower, never pull a farther, more frequent stop into view. When it is a commuter's re-search that
finds a faster option (their nearby stops only had a slow route that is now gone), the change is counted as zero, not as a gain:
only losses from a cut are counted.

| Scenario | Change to the stop × route table |
|---|---|
| `baseline` | none |
| `headway_x2` | every headway doubled (half the night trips) |
| `headway_half` | reference: every headway halved (twice the night trips) |
| `no_b1_owl` | B1 OWL removed (the night bus replacing the Broad Street Line) |
| `no_l1_owl` | L1 OWL removed (the night bus replacing the Market–Frankford Line) |
| `improve_tiers` | 30/60-min tiers: headways over 30 and up to 60 min shortened to 30 min, over 60 min to 60 min; 30 min or less unchanged |
| `improve_cap15` | Cap 15 min: headways longer than 15 min shortened to 15 min |
| `improve_top10` | Top 10 routes doubled: service doubled on the 10 routes whose feeder blocks carry the most night walkers (step 5b) |

**Affected.**
- Route cut: the chosen route is removed and access time rises by 10 minutes or more, or no night stop is left within 1,600 m.
- Doubled headways: new access time at least 1.5 × baseline (headline share); maps use the change in minutes, because almost
  everyone crosses 1.5 ×.
- Improvement: access time falls by 10 minutes or more ("benefits").
- Safety, every scenario: poorly lit walk rises by 100 m or more, or the new stop is poorly lit when the old one was not.

Figures use the main versions (home `w_total`, work `w_pums`); tables list every version.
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
from matplotlib.patches import Patch

import config
from config import OUT
from src import corridors, network, od as odm, scenarios

HOME_W = ["w_overnight", "w_evening", "w_total"]
WORK_W = [f"w_{k}" for k in config.WORK_VERSIONS]
MAIN_W = {"home": "w_total", "work": "w_pums"}
CUTS, IMPROVE = ["headway_x2", "no_b1_owl", "no_l1_owl"], ["improve_tiers", "improve_cap15", "improve_top10"]
LABEL = {"baseline": "Baseline", "headway_x2": "Headways doubled", "headway_half": "All headways halved", "no_b1_owl": "No B1 OWL", "no_l1_owl": "No L1 OWL",
         "improve_tiers": "30/60-min tiers", "improve_cap15": "Cap 15 min", "improve_top10": "Top 10 routes doubled"}
RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})


def wmean(x, w):
    ok = x.notna()
    return (x[ok] * w[ok]).sum() / w[ok].sum()


def wshare(flag, w):
    return (flag * w).sum() / w.sum()
""")

md("""
## 1. Inputs
""")
code("""
nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
edges = gpd.read_parquet(OUT["00_network"]["edges"])
net = network.to_pandana(nodes, edges)
net.precompute(config.SEARCH_RADIUS_M)
stop_routes = pd.read_parquet(OUT["03_service"]["stop_routes"])
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"])
snodes = corridors.stop_nodes(net, owl_stops)
el = pd.read_parquet(OUT["05a_lighting"]["edge_lighting"])
sl = pd.read_parquet(OUT["05a_lighting"]["stop_lighting"])
demand = {"home": (pd.read_parquet(OUT["04_access"]["home"]).set_index("node_id"), HOME_W),
          "work": (pd.read_parquet(OUT["04_access"]["work"]).set_index("node_id"), WORK_W)}

# Step 4b night OD flows (home node -> work block), built once as in step 4b
PHL = config.STATE_FIPS + config.COUNTY_FIPS
od_all = pd.read_csv(config.RAW / "lodes" / f"pa_od_main_{config.OD_JOB_TYPE}_{config.LODES_YEAR}.csv.gz",
                     dtype={"h_geocode": str, "w_geocode": str})
od = od_all[od_all.h_geocode.str.startswith(PHL) & od_all.w_geocode.str.startswith(PHL)]
lookup = pd.read_parquet(OUT["02_place"]["block_nodes"])
od_flows = odm.night_od_flows(od, pd.read_csv(OUT["01_profile"]["si_night_share"]), pd.read_parquet(OUT["02_place"]["work_blocks"]), lookup)
print(f"{len(owl_stops):,} night stops, {len(stop_routes):,} stop × route rows; {len(od_flows):,} night OD flows")

# Baseline candidate stops (the 3 nearest night stops of every node), kept fixed in every scenario
from src import access
base_cands = {e: access.nearest_stops(net, demand[e][0].index, owl_stops) for e in demand}
""")

md("""
## 2. Run the scenarios
""")
code("""
runs, conn, tables = {}, {}, {}
for name, kw in config.SCENARIOS.items():
    sr = scenarios.apply_scenario(stop_routes, **kw)
    tables[name] = sr
    runs[name] = scenarios.run_scenario(net, sr, demand, owl_stops, edges, el, sl, snodes, base_cands)
    res_h, cand_h, _ = runs[name]["home"]
    cand_w = runs[name]["work"][1]
    f = odm.od_connectivity(od_flows, res_h.reset_index()[["node_id", "route_short_name"]], cand_h, cand_w, lookup,
                            odm.route_adjacency(sr, owl_stops))
    conn[name] = f.groupby("category").flow.sum() / f.flow.sum()
    print(f"{name}: done")
""")

md("""
## 3. Checks

The baseline must reproduce steps 4 and 5b exactly. Removing B1 OWL may only change nodes that had B1 OWL among their candidates
(removing a stop can let a farther stop into the 3 nearest, so it is not limited to nodes that chose B1 OWL).
""")
code("""
for end in ["home", "work"]:
    b = runs["baseline"][end][0]
    s4 = demand[end][0]
    s5 = pd.read_parquet(OUT["05b_corridors"]["commuter_safety"]).query("end == @end").set_index("node_id")
    d4 = (b.access_min - s4.access_min).abs().max()
    d5 = (b.poorly_lit_walk_m - s5.poorly_lit_walk_m.reindex(b.index)).abs().max()
    print(f"{end}: max difference from step 4 access_min {d4:.2e} min; from step 5b poorly lit walk {d5:.2e} m")
for end in ["home", "work"]:
    b, s = runs["baseline"][end][0], runs["no_b1_owl"][end][0]
    changed = ~((b.route_short_name == s.route_short_name) & (b.stop_id == s.stop_id) | (b.no_service & s.no_service))
    had_b1 = b.index.isin(runs["baseline"][end][1].query("route_short_name == 'B1 OWL'").node_id)
    print(f"{end}: {changed.sum():,} nodes change under no_b1_owl; all had B1 OWL among their candidates: {bool((~changed | had_b1).all())}")
for n in ["headway_x2", "no_b1_owl", "no_l1_owl"]:
    for end in ["home", "work"]:
        dd = runs[n][end][0].access_min - runs["baseline"][end][0].access_min
        print(f"{n} {end}: nodes faster than baseline: {(dd < -1e-9).sum()}")
""")

md("""
## 4. Compare with the baseline

Per node: change in walk, delay (wait) and access minutes among nodes served in both runs; loss of service; route change; the
affected flags defined above.
""")
code("""
SPEC = dict(config.SCENARIOS)


def compare(name, end):
    b, s = runs["baseline"][end][0], runs[name][end][0]
    d = s.join(b[["stop_id", "route_short_name", "walk_min", "delay_min", "access_min", "no_service", "poorly_lit_walk_m",
                  "stop_poorly_lit"]], rsuffix="_b")
    both = ~d.no_service & ~d.no_service_b
    for c in ["walk_min", "delay_min", "access_min", "poorly_lit_walk_m"]:
        d["d_" + c] = (d[c] - d[c + "_b"]).where(both)
    # Nodes whose candidate stops all lost service re-search farther stops; a gain there is an artefact of the 3-stop rule
    gain = d.fallback.fillna(False).astype(bool) & (d.d_access_min < 0)
    d.loc[gain, ["d_walk_min", "d_delay_min", "d_access_min"]] = 0
    d["fallback_gain"] = gain
    d["lost_service"] = d.no_service & ~d.no_service_b
    d["route_changed"] = both & (d.route_short_name != d.route_short_name_b)
    drop = SPEC[name].get("drop_routes", [])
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


cmp = {(n, e): compare(n, e) for n in CUTS + ["headway_half"] + IMPROVE for e in ["home", "work"]}
rows = []
for (n, e), d in cmp.items():
    for w in demand[e][1]:
        rows.append({"scenario": n, "end": e, "weight": w.removeprefix("w_"),
                     "d_wait_min": wmean(d.d_delay_min, d[w]), "d_walk_min": wmean(d.d_walk_min, d[w]),
                     "d_access_min": wmean(d.d_access_min, d[w]), "lost_service_%": 100 * wshare(d.lost_service, d[w]),
                     "route_changed_%": 100 * wshare(d.route_changed, d[w]), "affected_%": 100 * wshare(d.affected, d[w]),
                     "safety_affected_%": 100 * wshare(d.safety_affected, d[w])})
summary = pd.DataFrame(rows)
summary.round(2)
""")
md("""
**Figure 6A.** Mean change in wait and walk per night-shift commuter, by scenario (home end, `w_total`; work end, `w_pums`).
""")
code("""
main = summary[summary.weight.isin(["total", "pums"])].set_index(["scenario", "end"])
order = ["no_b1_owl", "no_l1_owl"] + IMPROVE
fig, axs = plt.subplots(1, 2, figsize=(14, 4.8), sharey=True)
for ax, end in zip(axs, ["home", "work"]):
    m = main.xs(end, level="end")
    b = m.loc[order]
    y = np.arange(len(order))[::-1]
    ax.barh(y, b.d_wait_min, color="#2a78d6", height=0.6, label="Wait (schedule delay)")
    ax.barh(y, b.d_walk_min, left=np.where(np.sign(b.d_walk_min) == np.sign(b.d_wait_min), b.d_wait_min, 0), color="#bdbcb7",
            height=0.6, label="Walk")
    for yi, v in zip(y, b.d_access_min):
        ax.text(v, yi, f" {v:+.1f} min ", va="center", ha="left" if v >= 0 else "right", fontsize=9)
    for ref in ["headway_x2", "headway_half"]:
        v = m.loc[ref, "d_access_min"]
        ax.axvline(v, color="0.35", lw=1, ls="--")
        ax.text(v, len(order) - 0.35, f"{LABEL[ref]}\\n{v:+.1f} min", ha="center", va="bottom", fontsize=8.5, color="0.25")
    ax.axvline(0, color="0.3", lw=0.8)
    ax.set_yticks(y, [LABEL[n] for n in order])
    ax.set_xticks([]); ax.spines["bottom"].set_visible(False)
    lo, hi = ax.get_xlim(); ax.set_xlim(lo * 1.45, hi * 1.3)
    ax.set_ylim(-0.6, len(order) + 0.6)
    ax.set_title("Where commuters live" if end == "home" else "Where night-shift workers work", pad=22)
axs[0].legend(loc="lower right", frameon=False, fontsize=9)
fig.suptitle("Figure 6A. Change in access time per night-shift commuter (minutes); dashed lines: every headway doubled or halved")
fig.tight_layout(rect=(0, 0, 1, 0.95))
""")
md("""
**Frequency moves access time; single route cuts barely move the average.** Doubling every headway adds about 23 minutes per commuter
at home (20 at work), almost all of it wait: walking barely changes, because people keep their stop and simply wait longer. 97% of
commuters see their access time grow by half or more. The mirror reference, halving every headway (twice the night trips), saves
11.4 minutes at home and 9.8 at work. Removing B1 OWL or L1 OWL adds under half a minute on average at home, because only about 2% of
commuters board either line at the home end. Against the two references: A recovers about half of what doubling all service would
(6.0 of 11.4 minutes) with about a quarter of the extra trips (28% against 100%); B goes beyond it (15.6 minutes) but needs 181% more
trips; C stays well below it (3.1 minutes).
""")

md("""
## 5. Service cuts

### Doubled headways
""")
code("""
nt = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
node_tract = gpd.sjoin(nodes[["node_id", "geometry"]], nt, predicate="within").set_index("node_id").tract_geoid


def tract_mean(d, col, w):
    x = d.assign(t=d.index.map(node_tract), v=d[col] * d[w], ww=d[w].where(d[col].notna()))
    g = x.groupby("t")[["v", "ww"]].sum()
    return g.v / g.ww


def tract_map(ax, values, breaks, labels, title, ramp=RAMP):
    v = nt.tract_geoid.map(values)
    has = v.notna()
    nt[~has].plot(ax=ax, color="#e9e8e4", edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
    nt[has].plot(ax=ax, color=[ramp[i] for i in np.digitize(v[has], breaks)], edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(ramp, labels)], loc="lower right", frameon=False, fontsize=8.5)
    ax.set_axis_off()
    ax.set_title(title, fontsize=11)


d = cmp[("headway_x2", "home")]
print(f"Access time at least 1.5 × baseline: {100 * wshare(d.affected, d.w_total):.1f}% of home-end commuters; "
      f"mean ratio {wmean(d.access_min / d.access_min_b, d.w_total):.2f}")
fig, ax = plt.subplots(figsize=(9, 8.5))
tract_map(ax, tract_mean(d, "d_access_min", "w_total"), [15, 20, 25, 30], ["Under 15 min", "15–20", "20–25", "25–30", "30 min or more"],
          "Figure 6B. Added access time per commuter when headways double (home end)")
fig.tight_layout()
""")
md("""
**Doubling hurts most where waits were already long.** The added time equals the old schedule delay, so commuters on routes that ran
every 50–100 minutes lose 25–50 minutes, while those on frequent corridors lose under 15. The largest losses fall in the northwest,
the far Northeast and parts of North and West Philadelphia, the same places with the slowest access in step 4.
""")
md("""
### Removing B1 OWL or L1 OWL
""")
code("""
fig, axs = plt.subplots(1, 2, figsize=(15, 7.5))
for ax, n in zip(axs, ["no_b1_owl", "no_l1_owl"]):
    d = cmp[(n, "home")]
    share = d.assign(a=d.affected * d.w_total).assign(t=d.index.map(node_tract)).groupby("t")[["a", "w_total"]].sum()
    tract_map(ax, 100 * share.a / share.w_total, [1, 5, 10, 25], ["Under 1%", "1–5%", "5–10%", "10–25%", "25% or more"],
              f"{LABEL[n]}: % of the tract's night-shift commuters affected")
fig.suptitle("Figure 6C. Share of all night-shift commuters living in each tract whose night route is removed\\n"
             "and whose walk + wait rises by 10 min or more (home end)")
fig.tight_layout(rect=(0, 0, 1, 0.93))
""")
code("""
rows = []
for n in ["no_b1_owl", "no_l1_owl"]:
    for e in ["home", "work"]:
        d, w = cmp[(n, e)], MAIN_W[e]
        riders = d.route_short_name_b.isin(SPEC[n]["drop_routes"])
        r = d[riders]
        rows.append({"scenario": n, "end": e, "riders": r[w].sum(), "riders_%": 100 * wshare(riders, d[w]),
                     "mean_added_min": wmean(r.d_access_min, r[w]), "added_10_min_or_more": (r[w] * (r.d_access_min >= 10)).sum(),
                     "lost_service": (r[w] * r.lost_service).sum(), "new_route_top": r.route_short_name.value_counts().index[0]})
pd.DataFrame(rows).round(1)
""")
md("""
Connectivity (step 4b classes): share of night-shift OD flows inside the city by class, per scenario.
""")
code("""
cc = pd.DataFrame(conn).T.reindex(columns=list("ABCDE")).mul(100)
cc.columns = [f"{k}: {v}" for k, v in odm.CLASSES.items()]
cc.round(2)
""")
md("""
**Route cuts hit few people, but hit them hard, and break connections.** B1 OWL riders at the home end (about 1,000 commuters)
lose 26 minutes on average and L1 OWL riders 18 minutes; at the work end B1 OWL carries 7% of workers, who lose 19 minutes. Almost no
one loses service outright, because other night routes are still within reach; they are slower, not absent. The affected tracts
line Broad Street (B1) and the Market–Frankford corridor (L1): these lines run far more often than the buses around them, so there
is no equally frequent fallback. Connectivity shows the wider cost: without either line, about 2 points of night OD flows move from
"one transfer" to "not connected", because the two OWL lines are the main transfer links between the bus routes.
""")

md("""
## 6. Improvements

The three improvement options side by side. Extra trips = night trips added across all route × direction pairs between midnight and
5 am (each pair counted at its busiest stop).
""")
code("""
base_trips = scenarios.night_trips(tables["baseline"])
rows = []
for n in IMPROVE + ["headway_half"]:
    row = {"option": LABEL[n] + (" (reference)" if n == "headway_half" else ""), "extra_night_trips": scenarios.night_trips(tables[n]) - base_trips}
    row["extra_%"] = 100 * row["extra_night_trips"] / base_trips
    for e in ["home", "work"]:
        d, w = cmp[(n, e)], MAIN_W[e]
        row[f"{e}_mean_saving_min"] = -wmean(d.d_access_min, d[w])
        row[f"{e}_saving_10_min_or_more"] = (d[w] * d.affected).sum()
        row[f"{e}_saving_10_min_or_more_%"] = 100 * wshare(d.affected, d[w])
    row["home_saving_per_100_extra_trips_min"] = 100 * row["home_mean_saving_min"] / row["extra_night_trips"]
    rows.append(row)
improve = pd.DataFrame(rows).set_index("option")
improve.round(1)
""")
code("""
fig, axs = plt.subplots(1, 3, figsize=(18, 6.5))
for ax, n in zip(axs, IMPROVE):
    d = cmp[(n, "home")]
    tract_map(ax, -tract_mean(d, "d_access_min", "w_total"), [2, 5, 10, 20], ["Under 2 min", "2–5", "5–10", "10–20", "20 min or more"],
              f"{LABEL[n]}")
fig.suptitle("Figure 6D. Access time saved per commuter under the three improvement options (home end)")
fig.tight_layout(rect=(0, 0, 1, 0.95))
""")
md("""
**The three options differ in where and how much they help.**
- **30/60-min tiers** brings every route to at least half-hourly service, or hourly for the slowest: 216 extra trips (+28%) save
  6.0 minutes per commuter at home (4.3 at work), and 30% of home-end commuters save 10 minutes or more. Gains are spread across
  the city and are largest where routes ran every 40–60 minutes, such as the island southwest of City Hall from step 4. Per extra
  trip it saves the most of the three options.
- **Cap 15 min** makes the wait small everywhere: 56% of home-end commuters save 10 minutes or more, most in the northwest, far
  Northeast and North Philadelphia, but it needs almost three times today's night trips (+181%).
- **Top 10 routes doubled** helps the Northeast and the Broad and Market corridors (3.1 minutes at home, 4.1 at work) for 26%
  more trips. These routes are already among the most frequent, so each added trip saves less than under the tiers.

""")

md("""
## 7. Walking and lighting under the scenarios

Safety changes per scenario are in the summary table (section 4, `safety_affected_%`). For the route cuts, block flows (step 5b) are
recomputed to find blocks where night walking rises and that are poorly lit.
""")
code("""
blocks = gpd.read_parquet(OUT["05b_corridors"]["blocks"])
walked = set().union(*(runs[n][e][2].index for n in ["baseline", "no_b1_owl", "no_l1_owl"] for e in ["home", "work"]))
match = corridors.match_to_blocks(edges[edges.edge_id.isin(walked)], blocks)


def block_total(name):
    f = pd.concat([runs[name]["home"][2].w_total, runs[name]["work"][2].w_pums], axis=1).fillna(0).sum(axis=1).to_frame("total")
    return corridors.block_flows(f, edges, match, blocks).total


bt = {n: block_total(n) for n in ["baseline", "no_b1_owl", "no_l1_owl"]}
nbh = gpd.read_file(config.RAW / "neighborhoods" / "philadelphia-neighborhoods.geojson").to_crs(config.CRS)
rows = []
for n in ["no_b1_owl", "no_l1_owl"]:
    ch = (bt[n].reindex(blocks.block_id, fill_value=0) - bt["baseline"].reindex(blocks.block_id, fill_value=0))
    x = blocks.assign(added=ch.to_numpy())
    x = x[(x.added >= 5) & x.poorly_lit]
    x["neighbourhood"] = gpd.sjoin(gpd.GeoDataFrame(geometry=x.geometry.interpolate(0.5, normalized=True)), nbh[["MAPNAME", "geometry"]],
                                   predicate="within").MAPNAME.groupby(level=0).first()
    print(f"{n}: {len(x)} poorly lit blocks gain 5 or more night walkers")
    rows.append(x.assign(scenario=n)[["scenario", "neighbourhood", "name", "added", "density_per_100m"]])
pd.concat(rows).sort_values("added", ascending=False).head(10).round(1)
""")
md("""
**Lighting barely changes under any scenario.** Fewer than 1% of commuters gain 100 m of poorly lit walking or a newly poorly lit
stop, and no poorly lit block gains five or more night walkers when B1 OWL or L1 OWL is removed: riders who switch move to nearby
stops on the same lit main streets. The cost of a cut is time, not darkness.
""")

md("""
## 8. Cutting cost while keeping access

Night service is spread very unevenly: some routes carry hundreds of night-shift commuters per trip, others almost none. This section
asks how many night trips could be saved with little loss of access, and whether the same budget could buy better access.
- **Drop no-rider routes:** drop the routes that no night-shift commuter in the city chooses at baseline.
- **Least-loss cuts (10% and 20%):** drop each route on its own, measure the added access minutes summed over all commuters (home
  `w_total` + work `w_pums`), divide by the night trips saved, and drop routes from the cheapest up until 10% and 20% of night trips
  are saved. Routes whose removal leaves anyone without a night stop are never dropped.
- **Cuts reallocated (same budget):** spend the trips saved by the 10% least-loss cuts on the slowest route directions still running, moving each to
  the next tier (over 60 min -> 60, over 30 min -> 30), in order of riders helped per added trip, until the saved trips are used up.

Riders outside the city (some routes mainly serve the suburbs) are not in the model, so the cost of dropping suburban routes is
understated.
""")
code("""
base_trips = scenarios.night_trips(stop_routes)
base_res = {e: runs["baseline"][e][0] for e in ["home", "work"]}
riders = pd.concat([base_res[e].groupby("route_short_name")[MAIN_W[e]].sum() for e in ["home", "work"]], axis=1).sum(axis=1)
rows = []
for r in sorted(stop_routes.route_short_name.unique()):
    sr = scenarios.apply_scenario(stop_routes, drop_routes=[r])
    loss = lost = 0
    for e in ["home", "work"]:
        d, w = demand[e][0], MAIN_W[e]
        ch = access.run_access(net, d.index, sr, owl_stops, base_cands[e])[0].set_index("node_id")
        b = base_res[e]
        both = ~ch.no_service & ~b.no_service
        dd = (ch.access_min - b.access_min).where(~(ch.fallback & (ch.access_min < b.access_min)), 0)
        loss += (dd * d[w])[both].sum()
        lost += d[w][ch.no_service & ~b.no_service].sum()
    rows.append({"route": r, "riders": riders.get(r, 0), "trips_saved": base_trips - scenarios.night_trips(sr),
                 "person_min_added": loss, "lost_service": lost})
rank = pd.DataFrame(rows).assign(min_per_trip_saved=lambda x: x.person_min_added / x.trips_saved)
rank = rank.sort_values(["lost_service", "min_per_trip_saved"]).reset_index(drop=True)
print(f"{len(rank)} routes, {base_trips:.0f} night trips; routes that would leave someone without a night stop: {(rank.lost_service > 0).sum()}")
rank.round(1).head(15)
""")
code("""
zero = rank.route[rank.riders == 0].tolist()
ok = rank[rank.lost_service == 0]
pick = {t: ok.route[: int((ok.trips_saved.cumsum() < t * base_trips).sum()) + 1].tolist() for t in config.TRIM_TARGETS}

# Cuts reallocated: upgrade the slowest route directions with the trips the 10% least-loss cuts save
keep = scenarios.apply_scenario(stop_routes, drop_routes=pick[config.REALLOC_FROM])
budget = base_trips - scenarios.night_trips(keep)
rd = keep.groupby(["route_short_name", "direction_id"]).headway_min.min().rename("headway").reset_index()
rd_riders = pd.concat([base_res[e].groupby(["route_short_name", "direction_id"])[MAIN_W[e]].sum() for e in ["home", "work"]], axis=1).sum(axis=1)
rd["riders"] = [rd_riders.get((r, k), 0) for r, k in zip(rd.route_short_name, rd.direction_id)]
rd["new"] = np.select([rd.headway > 60, rd.headway > 30], [60, 30], np.nan)
rd = rd.dropna(subset=["new"])
rd["cost"] = config.NIGHT_WINDOW_MIN / rd.new - config.NIGHT_WINDOW_MIN / rd.headway
rd["value"] = rd.riders * 0.5 * (rd.headway - rd.new) / rd.cost
rd = rd.sort_values("value", ascending=False)
up = rd[rd.cost.cumsum() <= budget]
upgrade = {(r, k): v for r, k, v in zip(up.route_short_name, up.direction_id, up.new)}

EFF = {"trim_zero": {"drop_routes": zero},
       **{f"trim_greedy{int(100 * t)}": {"drop_routes": pick[t]} for t in config.TRIM_TARGETS},
       "realloc10": {"drop_routes": pick[config.REALLOC_FROM], "headway_upgrade": upgrade}}
LABEL.update({"trim_zero": "Drop no-rider routes", "trim_greedy10": "Least-loss cuts 10%",
              "trim_greedy20": "Least-loss cuts 20%", "realloc10": "Cuts reallocated"})
SPEC.update(EFF)
for name, kw in EFF.items():
    sr = scenarios.apply_scenario(stop_routes, **kw)
    tables[name] = sr
    runs[name] = scenarios.run_scenario(net, sr, demand, owl_stops, edges, el, sl, snodes, base_cands)
    res_h, cand_h, _ = runs[name]["home"]
    f = odm.od_connectivity(od_flows, res_h.reset_index()[["node_id", "route_short_name"]], cand_h, runs[name]["work"][1], lookup,
                            odm.route_adjacency(sr, owl_stops))
    conn[name] = f.groupby("category").flow.sum() / f.flow.sum()
    for e in ["home", "work"]:
        cmp[(name, e)] = compare(name, e)
print(f"Drop no-rider routes drops {len(zero)} routes: {', '.join(zero)}")
for n in ["trim_greedy10", "trim_greedy20"]:
    for e in ["home", "work"]:
        d, w = cmp[(n, e)], MAIN_W[e]
        print(f"{n} {e}: commuters whose nearby stops all lose service and who find a faster stop farther away (counted as 0): "
              f"{100 * wshare(d.fallback_gain, d[w]):.1f}%")
for t in config.TRIM_TARGETS:
    print(f"Least-loss cuts {t:.0%} drop {len(pick[t])} routes: {', '.join(pick[t])}")
print(f"Cuts reallocated spends {budget:.0f} trips on {len(upgrade)} route directions: "
      f"{', '.join(f'{r} dir {k} -> {v:.0f} min' for (r, k), v in upgrade.items())}")
""")
code("""
COST = ["headway_x2", "no_b1_owl", "no_l1_owl", "trim_zero", "trim_greedy10", "trim_greedy20", "realloc10", "improve_top10",
        "improve_tiers", "headway_half", "improve_cap15"]
rows = []
for n in COST:
    row = {"scenario": LABEL[n], "trips_change_%": 100 * (scenarios.night_trips(tables[n]) - base_trips) / base_trips}
    for e in ["home", "work"]:
        d, w = cmp[(n, e)], MAIN_W[e]
        row[f"{e}_d_access_min"] = wmean(d.d_access_min, d[w])
        row[f"{e}_worse_10_%"] = 100 * wshare(d.worse_10, d[w])
        row[f"{e}_better_10_%"] = 100 * wshare(d.better_10, d[w])
    row["not_connected_%"] = 100 * conn[n].get("D", 0)
    rows.append(row)
cost = pd.DataFrame(rows).set_index("scenario")
cost.round(1)
""")
md("""
**Figure 6F.** Night trips against access time: every scenario's change in night trips (x) and in mean access time per home-end
commuter (y). Points below the dashed line through the baseline and the two "every headway" references do better than scaling all
service up or down evenly.
""")
code("""
GROUP = {"headway_x2": "ref", "headway_half": "ref", "no_b1_owl": "cut", "no_l1_owl": "cut", "improve_tiers": "improve",
         "improve_cap15": "improve", "improve_top10": "improve", "trim_zero": "cost", "trim_greedy10": "cost",
         "trim_greedy20": "cost", "realloc10": "cost"}
GC = {"ref": ("#6f6e69", "Every headway doubled / halved"), "cut": ("#eb6834", "Route cuts"),
      "improve": ("#2a78d6", "Improvements"), "cost": ("#c43d8f", "Cost-saving and reallocation")}
CROWD = {"trim_greedy20": (150, 30), "trim_greedy10": (140, 55), "trim_zero": (130, 80), "no_l1_owl": (120, 105), "no_b1_owl": (110, 130),
         "realloc10": (-8, -14)}
fig, ax = plt.subplots(figsize=(11, 6.5))
x = cost["trips_change_%"]; y = cost["home_d_access_min"]
ref = cost.loc[[LABEL["headway_x2"], LABEL["headway_half"]]]
xs = np.array([ref["trips_change_%"].iloc[0], 0, ref["trips_change_%"].iloc[1]])
ys = np.array([ref["home_d_access_min"].iloc[0], 0, ref["home_d_access_min"].iloc[1]])
ax.plot(xs, ys, color="0.6", ls="--", lw=1)
ax.axhline(0, color="0.8", lw=0.8); ax.axvline(0, color="0.8", lw=0.8)
for n in COST:
    c = GC[GROUP[n]][0]
    xi, yi = x[LABEL[n]], y[LABEL[n]]
    ax.scatter(xi, yi, s=60, color=c, zorder=3, edgecolor="white", linewidth=1.5)
    off = CROWD.get(n, (6, 4))
    ax.annotate(LABEL[n], (xi, yi), xytext=off, textcoords="offset points", fontsize=8.5, color="0.2", ha="left" if off[0] >= 0 else "right",
                arrowprops=dict(arrowstyle="-", color="0.6", lw=0.7) if n in CROWD else None)
ax.scatter(0, 0, s=60, color="0.15", zorder=3); ax.annotate("Baseline", (0, 0), xytext=(6, -12), textcoords="offset points", fontsize=8.5)
ax.set_xlabel("Change in night trips, midnight–5 am (%)")
ax.set_ylabel("Change in mean access time, home end (min)")
ax.legend(handles=[plt.Line2D([], [], marker="o", ls="", color=c, label=l) for c, l in GC.values()], loc="upper right", frameon=False, fontsize=9)
ax.set_title("Figure 6F. Night trips against access time, every scenario")
fig.tight_layout()
""")
md("""
**Many night trips can go with almost no loss, and the same budget can buy much better access.**
- **Drop no-rider routes:** the 7 routes no night-shift commuter in the city chooses (104, 109, 115, 76, D1, D2, M1) carry 5% of night trips. They
  mainly serve the suburbs, so their cost falls outside this model.
- **Least-loss cuts:** dropping the 15 routes with the least loss per trip saved removes 10% of night trips with no change in mean access and no
  commuter 10 minutes worse off; at 20% of trips (24 routes) the mean rises by 0.1 minute and 0.3% of home-end commuters lose 10
  minutes or more. These routes run rarely and their riders have a nearby alternative that is as good or better. For 2–6% of
  commuters, the dropped route was the only one at their 3 nearest stops and a faster route lies just beyond: in the model they come
  out faster, which is counted as no change (see Method).
- **Cuts reallocated:** spending the trips the 10% least-loss cuts save on the slowest well-used route directions keeps the budget flat (−0.4% trips) and saves
  5.3 minutes per commuter at home, close to the 30/60-min tiers (6.0 minutes) which needs 28% more trips. All points below the dashed line do
  better than scaling every route evenly; the reallocation sits furthest below it.
- **Route cuts B1 OWL and L1 OWL** save about as many trips as dropping the no-rider routes but cost their riders 18–26 minutes: which routes are cut matters
  far more than how many trips are cut.
""")
code("""
fig, axs = plt.subplots(1, 3, figsize=(18, 6.5))
for ax, n in zip(axs, ["trim_greedy10", "trim_greedy20", "realloc10"]):
    d = cmp[(n, "home")]
    v = tract_mean(d, "d_access_min", "w_total")
    tract_map(ax, v, [-5, -1, 1, 5], ["Saves 5 min or more", "Saves 1–5", "Within 1 min", "Adds 1–5", "Adds 5 min or more"], LABEL[n],
              ramp=["#143c70", "#5f9be0", "#e9e8e4", "#f4a582", "#c0392b"])
fig.suptitle("Figure 6G. Change in access time per commuter under the cost-saving scenarios (home end)")
fig.tight_layout(rect=(0, 0, 1, 0.95))
""")
md("""
The least-loss cuts leave almost every tract within a minute of its baseline; the few tracts that lose time at 20% lie along the dropped
routes in Northwest and Southwest Philadelphia. The reallocation spreads its gains widely, most of all in the Northeast, the northwest and parts of
North and South Philadelphia, where the upgraded routes ran every 40 minutes or less often.
""")

md("""
## 9. Save
""")
code("""
res = pd.concat([d.assign(scenario=n, end=e) for (n, e), d in cmp.items()]).reset_index()
keep = ["scenario", "end", "node_id"] + HOME_W + WORK_W + ["stop_id", "route_short_name", "walk_min", "delay_min", "access_min",
        "no_service", "poorly_lit_walk_m", "stop_poorly_lit", "d_walk_min", "d_delay_min", "d_access_min", "lost_service",
        "route_changed", "affected", "safety_affected"]
res = res[[c for c in keep if c in res.columns]]
res.to_parquet(OUT["06_scenarios"]["results"])
summary.to_csv(OUT["06_scenarios"]["summary"], index=False)
rank.to_csv(OUT["06_scenarios"]["route_rank"], index=False)
cost.to_csv(OUT["06_scenarios"]["cost"])
tr = []
for (n, e), d in cmp.items():
    w = MAIN_W[e]
    x = d.assign(t=d.index.map(node_tract), a=d.affected * d[w], s=d.safety_affected * d[w], v=d.d_access_min * d[w],
                 ww=d[w].where(d.d_access_min.notna()))
    g = x.groupby("t")[[w, "a", "s", "v", "ww"]].sum()
    tr.append(pd.DataFrame({"scenario": n, "end": e, "tract_geoid": g.index, "commuters": g[w], "affected": g.a,
                            "safety_affected": g.s, "mean_d_access_min": g.v / g.ww}))
pd.concat(tr).to_parquet(OUT["06_scenarios"]["tracts"])
print(f"saved: {len(res):,} node rows")
""")

md("""
## 10. Conclusion

**Night access in Philadelphia is set by how often the buses come: halving service adds about 23 minutes to almost every night-shift
commuter and removing one OWL line costs its riders 18–26 minutes and breaks some connections, while lifting every route to at least
half-hourly service saves about 6 minutes for 28% more night trips, the best return of the options; a 15-minute cap saves 15.6
minutes but nearly triples night trips. Which routes run matters more than how many trips: about 10% of night trips can be cut with
no loss of access, and spending them on the slowest well-used routes saves about 5 minutes per commuter at no extra cost.**
""")
md("""
## 11. Limitations

- Trips are spread evenly over the night window, so a scenario changes the average wait; it cannot model cutting a specific hour.
  Step 6c tests a timetable-based wait.
- Riders are assumed to re-choose the best remaining stop and route at once; habits, transfers and in-vehicle time are not modelled.
- Improvement costs are counted as night trips only (no vehicle hours, operators or deadheading).
- The connectivity check (step 4b) is route topology only, with no timetable or direction check.
- Each commuter only considers their 3 nearest night stops (step 4). About 9% of home-end commuters have only slow routes there while a
  much faster route is a little farther; their baseline access is conservative, and gains that appear only because a cut sends them
  farther are counted as zero. Step 6c tests 10 candidate stops.
- Costs are night trips only; dropping a route also removes service for riders outside the city, who are not in the model.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
