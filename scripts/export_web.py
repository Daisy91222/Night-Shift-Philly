"""Export every file the website reads into data/web/ (site/PLAN.md section 4). Re-runnable; overwrites.

Only reads data/processed/ (plus GTFS shapes and the walk network) and calls existing src/ functions; no analysis is changed.
Run from the repo root in the night-shift environment:  python scripts/export_web.py
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import LineString

import config
from config import OUT
from src import access, gtfs, network, regression, scenarios

WEB = config.WEB
WEB.mkdir(parents=True, exist_ok=True)
MAIN_W = {"home": "w_total", "work": "w_pums"}
OWL = ["B1 OWL", "L1 OWL"]
SCEN = ["headway_x2", "headway_half", "no_b1_owl", "no_l1_owl", "improve_tiers", "improve_cap15", "improve_top10",
        "trim_zero", "trim_greedy10", "trim_greedy20", "realloc10"]
# Display labels as in notebook 06 (06_cost_scenarios.csv is indexed by them)
LABEL = {"headway_x2": "Headways doubled", "headway_half": "All headways halved", "no_b1_owl": "No B1 OWL",
         "no_l1_owl": "No L1 OWL", "improve_tiers": "30/60-min tiers", "improve_cap15": "Cap 15 min",
         "improve_top10": "Top 10 routes doubled", "trim_zero": "Drop no-rider routes", "trim_greedy10": "Least-loss cuts 10%",
         "trim_greedy20": "Least-loss cuts 20%", "realloc10": "Cuts reallocated"}
GROUP = {**{s: "increase" for s in ["headway_half", "improve_tiers", "improve_cap15", "improve_top10"]},
         **{s: "decrease" for s in ["headway_x2", "no_b1_owl", "no_l1_owl", "trim_zero", "trim_greedy10", "trim_greedy20"]},
         "realloc10": "realloc"}
MAX_FILE_MB, MAX_TOTAL_MB = 8, 25
notes = {}
t0 = time.time()


def log(msg):
    print(f"[{time.time() - t0:6.0f}s] {msg}", flush=True)


def wshare(flag, w):
    return (flag * w).sum() / w.sum()


def save_geo(gdf, name, ndigits=2):
    """Compact EPSG:4326 GeoJSON (no whitespace), coordinates snapped to 5 decimals, float properties rounded."""
    path = WEB / name
    g = gdf.to_crs(config.CRS_WGS84)
    num = g.select_dtypes("float").columns
    g[num] = g[num].round(ndigits)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-5)
    save_json(json.loads(g.to_json(drop_id=True)), name)
    return path


def save_json(obj, name):
    (WEB / name).write_text(json.dumps(obj, separators=(",", ":")))


def save_csv(df, name, ndigits=4):
    df.round(ndigits).to_csv(WEB / name, index=False)


def mb(p):
    return p.stat().st_size / 1e6


def specs():
    """Scenario code -> apply_scenario kwargs: config.SCENARIOS plus the cost-saving specs saved by notebook 06."""
    cost = json.load(open(OUT["06_scenarios"]["specs"]))
    for kw in cost.values():
        if "headway_upgrade" in kw:
            kw["headway_upgrade"] = {(r, d): h for r, d, h in kw["headway_upgrade"]}
    out = {**{k: v for k, v in config.SCENARIOS.items() if k != "baseline"}, **cost}
    assert set(out) == set(SCEN), set(out) ^ set(SCEN)
    return out


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
log("reading inputs")
nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
tb = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])
node_tract = gpd.sjoin(nodes[["node_id", "geometry"]], tb[["tract_geoid", "geometry"]], predicate="within") \
    .set_index("node_id").tract_geoid  # as in notebook 06
acc = {e: pd.read_parquet(OUT["04_access"][e]).set_index("node_id") for e in ["home", "work"]}
stop_routes = pd.read_parquet(OUT["03_service"]["stop_routes"])
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"])
day_stops = gpd.read_parquet(OUT["03_service"]["day_stops"])
st6 = pd.read_parquet(OUT["06_scenarios"]["tracts"]).reset_index(drop=True)
res6 = pd.read_parquet(OUT["06_scenarios"]["results"],
                       columns=["scenario", "end", "node_id", "w_total", "w_pums", "stop_id", "d_walk_min", "d_delay_min", "d_access_min", "affected",
                                "safety_affected"])
SPEC = specs()

# ---------------------------------------------------------------------------
# tracts.geojson
# ---------------------------------------------------------------------------
log("tracts")


def tract_wmean(d, col, w):
    x = d.assign(t=d.index.map(node_tract), v=d[col] * d[w], ww=d[w].where(d[col].notna()))
    g = x.groupby("t")[["v", "ww"]].sum()
    return g.v / g.ww


tr = tb[["tract_geoid", "geometry", "night", "night_density", "carfree_share", "bivar_class"]].rename(
    columns={"tract_geoid": "geoid"}).set_index("geoid")
tr["base_home"] = tract_wmean(acc["home"], "access_min", "w_total")
tr["base_work"] = tract_wmean(acc["work"], "access_min", "w_pums")
h = acc["home"].assign(t=acc["home"].index.map(node_tract), ns=acc["home"].no_service * acc["home"].w_total)
g = h.groupby("t")[["ns", "w_total"]].sum()
tr["no_service_home"] = 100 * g.ns / g.w_total
conn = pd.read_parquet(OUT["04b_od"]["tract_connectivity"]).set_index("home_tract")
tr["direct_pct"] = conn["direct_%"]
tr["connected_pct"] = conn["connected_%"]
st6["p"] = 100 * st6.affected / st6.commuters
for col, pre in [("mean_d_access_min", "d"), ("p", "p")]:
    w = st6.pivot_table(index="tract_geoid", columns=["scenario", "end"], values=col, dropna=False)
    for s in SCEN:
        for e in ["home", "work"]:
            tr[f"{pre}_{s}_{e}"] = w[(s, e)]
tracts_path = save_geo(tr.reset_index(), "tracts.geojson", ndigits=4)

# ---------------------------------------------------------------------------
# stops.geojson (day stops are used only for the day catchment below)
# ---------------------------------------------------------------------------
log("stops")
sl = pd.read_parquet(OUT["05a_lighting"]["stop_lighting"]).set_index("stop_id")
s = owl_stops.set_index("stop_id")
st = gpd.GeoDataFrame({"name": s.stop_name, "routes": s.routes, "best_headway": s.best_headway_min,
                       "poorly_lit": sl.poorly_lit.reindex(s.index).fillna(False).astype(bool),
                       "is_owl": s.routes.str.split(", ").apply(lambda r: bool(set(r) & set(OWL)))},
                      geometry=s.geometry, crs=s.crs)
st["users_home"] = acc["home"].groupby("stop_id").w_total.sum().reindex(st.index).fillna(0)
st["users_work"] = acc["work"].groupby("stop_id").w_pums.sum().reindex(st.index).fillna(0)
u = res6[res6.end == "home"].groupby(["scenario", "stop_id"]).w_total.sum().unstack("scenario")
for sc in SCEN:
    st[f"u_{sc}_home"] = u[sc].reindex(st.index).fillna(0)
stops_path = save_geo(st.rename_axis("stop_id").reset_index(), "stops.geojson")

# ---------------------------------------------------------------------------
# routes.geojson
# ---------------------------------------------------------------------------
log("routes (GTFS)")
rd_key = ["route_short_name", "direction_id"]
feed = gtfs.read_feed(config.RAW / "gtfs" / "google_bus")
night = gtfs.window_boardings(feed, config.GTFS_SERVICE_DATE, config.NIGHT_START_S, config.NIGHT_END_S)
night = night[night.route_short_name.isin(stop_routes.route_short_name.unique())]
pick = night.groupby(rd_key + ["shape_id"]).trip_id.nunique().rename("k").reset_index() \
    .sort_values("k").drop_duplicates(rd_key, keep="last")
sh = pd.read_csv(config.RAW / "gtfs" / "google_bus" / "shapes.txt", dtype={"shape_id": str})
sh = sh[sh.shape_id.isin(pick.shape_id)].sort_values(["shape_id", "shape_pt_sequence"])
lines = sh.groupby("shape_id")[["shape_pt_lon", "shape_pt_lat"]].apply(lambda g: LineString(g.to_numpy()))
base = stop_routes.groupby(rd_key).agg(n_trips=("n_trips", "max"), best_headway=("headway_min", "min")).reset_index()
rt = base.merge(pick[rd_key + ["shape_id"]], on=rd_key, how="left")
missing = rt.shape_id.isna().sum()
rt = gpd.GeoDataFrame(rt, geometry=rt.shape_id.map(lines), crs=config.CRS_WGS84).rename(columns={"route_short_name": "route"})
rt["is_owl"] = rt.route.isin(OWL)
for sc in SCEN:
    sr = scenarios.apply_scenario(stop_routes, **SPEC[sc])
    faster = sr.headway_min < stop_routes.headway_min.loc[sr.index] - 1e-9
    kept = set(zip(sr.route_short_name, sr.direction_id))
    up = set(zip(sr.route_short_name[faster], sr.direction_id[faster]))
    key = list(zip(rt.route, rt.direction_id))
    rt[f"st_{sc}"] = ["dropped" if k not in kept else "upgraded" if k in up else "none" for k in key]
rt = rt.to_crs(config.CRS)
rt["geometry"] = rt.simplify(config.m_to_ft(10))
routes_path = save_geo(rt.drop(columns="shape_id"), "routes.geojson")
notes["routes"] = f"{len(rt)} route × direction lines; {missing} without a night shape"

# ---------------------------------------------------------------------------
# catchments.geojson, coverage.json
# ---------------------------------------------------------------------------
log("network + coverage")
edges = gpd.read_parquet(OUT["00_network"]["edges"])
net = network.to_pandana(nodes, edges)
net.precompute(config.SEARCH_RADIUS_M)
allnodes = pd.Index(nodes.node_id)
kinds = {"day": day_stops, "night": owl_stops, "owl": owl_stops[owl_stops.stop_id.isin(st.index[st.is_owl])]}
cov, polys = {}, []
pts = nodes.set_index("node_id").geometry
for k, stops in kinds.items():
    cov[k] = access.coverage(net, allnodes, stops, category=f"web_{k}")
    log(f"  {k}: {len(stops):,} stops, {cov[k].sum():,} nodes within {config.COVERAGE_RADIUS_M} m; buffering")
    poly = pts[cov[k][cov[k]].index].buffer(config.m_to_ft(50), quad_segs=4).union_all()
    polys.append({"kind": k, "geometry": poly.simplify(config.m_to_ft(20))})
catch_path = save_geo(gpd.GeoDataFrame(polys, crs=config.CRS), "catchments.geojson")
coverage = {e: {k: round(100 * wshare(cov[k].reindex(acc[e].index).to_numpy(), acc[e][w].to_numpy()), 2) for k in kinds}
            for e, w in MAIN_W.items()}
coverage["stops"] = {k: len(v) for k, v in kinds.items()}
coverage["radius_m"] = config.COVERAGE_RADIUS_M
save_json(coverage, "coverage.json")

# ---------------------------------------------------------------------------
# blocks.geojson
# ---------------------------------------------------------------------------
log("blocks")
bl = gpd.read_parquet(OUT["05b_corridors"]["blocks"])
bl = bl[bl.total > 0][["block_id", "name", "home", "work", "total", "density_per_100m", "poorly_lit", "priority", "geometry"]] \
    .rename(columns={"density_per_100m": "density"})
bl["geometry"] = bl.simplify(config.m_to_ft(2))  # in EPSG:2272
blocks_path = save_geo(bl, "blocks.geojson")
notes["blocks"] = f"all {len(bl):,} blocks with total > 0, geometry simplified to 2 m"
if mb(blocks_path) > MAX_FILE_MB:
    keep = (bl.total >= bl.total.quantile(0.7)) | bl.priority
    bl = bl[keep]
    blocks_path = save_geo(bl, "blocks.geojson")
    notes["blocks"] = f"over {MAX_FILE_MB} MB: kept top 30% by total flow + all priority blocks ({len(bl):,} blocks)"

# ---------------------------------------------------------------------------
# baseline.json: citywide baseline numbers for Explore views 2-3 (definitions as in notebooks 04 and 05b)
# ---------------------------------------------------------------------------
log("baseline")


def wmedian(x, w):
    """Weighted median ignoring NaN (as in notebook 04)."""
    ok = x.notna() & (w > 0)
    x, w = x[ok].to_numpy(), w[ok].to_numpy()
    o = np.argsort(x)
    return x[o][np.searchsorted(np.cumsum(w[o]), w.sum() / 2)]


saf = pd.read_parquet(OUT["05b_corridors"]["commuter_safety"])
baseline = {"priority_blocks": int(bl.priority.sum())}
for e, w in MAIN_W.items():
    r, sf = acc[e][~acc[e].no_service], saf[saf.end == e]
    baseline[e] = {k: round(float(v), 2) for k, v in {
        "median_access_min": wmedian(r.access_min, r[w]), "median_walk_min": wmedian(r.walk_min, r[w]),
        "median_walk_m": wmedian(sf.walk_m, sf[w]), "median_delay_min": wmedian(r.delay_min, r[w]),
        "delay_share_pct": 100 * (r.delay_min * r[w]).sum() / (r.access_min * r[w]).sum(),
        "exposed_pct": 100 * wshare(sf.exposed, sf[w]), "stop_poorly_lit_pct": 100 * wshare(sf.stop_poorly_lit, sf[w]),
        "no_service_pct": 100 * wshare(acc[e].no_service, acc[e][w])}.items()}
for e, w in MAIN_W.items():
    baseline[e]["commuters"] = round(float(acc[e][w].sum()))
od = pd.read_csv(OUT["04b_od"]["summary"])
baseline["od_pct"] = {k: round(float(v), 2) for k, v in zip(od.category, od["share_%"])}  # A direct (chosen) .. E no night stop
save_json(baseline, "baseline.json")

# ---------------------------------------------------------------------------
# scenarios.json, equity.json
# ---------------------------------------------------------------------------
log("scenarios + equity")
cost = pd.read_csv(OUT["06_scenarios"]["cost"]).set_index("scenario")
rh = res6[res6.end == "home"]
rows = []
for sc in SCEN:
    c, d = cost.loc[LABEL[sc]], rh[rh.scenario == sc]
    rows.append({"id": sc, "label": LABEL[sc], "group": GROUP[sc], "trips_pct": c["trips_change_%"],
                 "d_home": c.home_d_access_min, "d_work": c.work_d_access_min,
                 "better10_home": c["home_better_10_%"], "worse10_home": c["home_worse_10_%"],
                 "better10_work": c["work_better_10_%"], "worse10_work": c["work_worse_10_%"],
                 "affected_home": 100 * wshare(d.affected, d.w_total), "safety_home": 100 * wshare(d.safety_affected, d.w_total),
                 "not_connected_pct": c["not_connected_%"],
                 **{f"d_{k}_{e}": float(np.average(x[f"d_{k}_min"].dropna(), weights=x.loc[x[f"d_{k}_min"].notna(), w]))
                    for e, w in MAIN_W.items() for x in [res6[(res6.scenario == sc) & (res6.end == e)]] for k in ["walk", "delay"]}})
scen = [{k: round(v, 3) if isinstance(v, float) else v for k, v in r.items()} for r in rows]
save_json(scen, "scenarios.json")

# Car-free quartiles exactly as notebook 06b (Figure 6E): home end, tracts without any night stop left out
t6 = st6[st6.end == "home"].assign(n=lambda x: x.commuters)
no_stop = t6.groupby("tract_geoid").mean_d_access_min.apply(lambda x: x.isna().all())
t6 = t6[~t6.tract_geoid.isin(no_stop[no_stop].index)]
acs = regression.acs_tracts().set_index("tract_geoid")
q = regression.quartile(acs.car_free.reindex(t6.drop_duplicates("tract_geoid").tract_geoid))
t6["q"] = t6.tract_geoid.map(q)
better = rh.assign(t=rh.node_id.map(node_tract), b=(rh.d_access_min <= -config.AFFECTED_DELTA_MIN) * rh.w_total) \
    .groupby(["scenario", "t"]).b.sum()
t6["better"] = [better.get((sc, t), 0.0) for sc, t in zip(t6.scenario, t6.tract_geoid)]
eq = []
for (sc, qq), x in t6.dropna(subset=["q"]).groupby(["scenario", "q"]):
    eq.append({"scenario": sc, "q": int(qq), "tracts": len(x), "commuters": round(x.n.sum(), 1),
               "affected_pct": round(100 * x.affected.sum() / x.n.sum(), 3),
               "better_pct": round(100 * x.better.sum() / x.n.sum(), 3),
               "mean_d_min": round((x.mean_d_access_min * x.n).sum() / x.n.sum(), 3)})
qr = acs.car_free.reindex(q.index).groupby(q).agg(["min", "max"])
save_json({"variable": "car_free", "end": "home",
           "quartiles": [{"q": int(k), "car_free_min": round(r["min"], 4), "car_free_max": round(r["max"], 4)} for k, r in qr.iterrows()],
           "rows": eq}, "equity.json")

# ---------------------------------------------------------------------------
# CSV tables, profile.json
# ---------------------------------------------------------------------------
log("tables")
save_csv(pd.read_csv(OUT["06b_regression"]["or_table"]), "or_table.csv")
save_csv(pd.read_csv(OUT["06c_sensitivity"]["results"]), "sensitivity.csv")
save_csv(pd.read_csv(OUT["06c_sensitivity"]["hotspots"]), "hotspots.csv")
prof = pd.read_csv(OUT["01_profile"]["profile"])
save_json({"profile": json.loads(prof.round(5).to_json(orient="records")),
           "params": json.load(open(OUT["01_profile"]["params"]))}, "profile.json")

# ---------------------------------------------------------------------------
# meta.json
# ---------------------------------------------------------------------------
files = sorted(p for p in WEB.iterdir() if p.is_file() and p.name not in (".gitkeep", "meta.json"))
meta = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "weights": MAIN_W, "scenarios": SCEN, "notes": notes,
        "files": {p.name: round(mb(p), 3) for p in files}}
save_json(meta, "meta.json")

# ---------------------------------------------------------------------------
# Checks (site/PLAN.md section 4)
# ---------------------------------------------------------------------------
print("\n" + "=" * 70 + "\nCHECKS\n" + "=" * 70)
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")


ref = pd.read_csv(OUT["04_access"]["coverage"]).set_index("weight")["day_% night_%".split()]
for e, w in MAIN_W.items():
    for k in ["day", "night"]:
        r = ref.loc[w, f"{k}_%"]
        check(f"coverage {e}/{k}", abs(coverage[e][k] - r) < 0.1, f"{coverage[e][k]:.2f}% vs 04 csv {r:.2f}%")
for r in scen:
    c = cost.loc[r["label"], "home_d_access_min"]
    check(f"d_home {r['id']}", abs(r["d_home"] - c) < 1e-3, f"{r['d_home']:+.2f} vs {c:+.2f}")
summ = pd.read_csv(OUT["06_scenarios"]["summary"]).query("weight == 'total' and end == 'home'").set_index("scenario")
for r in scen:
    if r["id"] in summ.index:
        check(f"affected_home {r['id']} vs 06 summary", abs(r["affected_home"] - summ.loc[r["id"], "affected_%"]) < 0.01,
              f"{r['affected_home']:.2f}%")
for r in scen:
    if r["id"] in summ.index:
        check(f"d_delay_home {r['id']} vs 06 summary", abs(r["d_delay_home"] - summ.loc[r["id"], "d_wait_min"]) < 0.01,
              f"{r['d_delay_home']:+.2f}")
check("od shares sum to 100", abs(sum(baseline["od_pct"].values()) - 100) < 0.1, str(baseline["od_pct"]))
for e, k, v in [("home", "median_access_min", 23.6), ("work", "median_access_min", 18.3), ("home", "delay_share_pct", 87),
                 ("home", "exposed_pct", 3.5), ("work", "exposed_pct", 8.6), ("home", "median_walk_m", 200)]:
    tol = 25 if k == "median_walk_m" else 0.5  # notebook text: rounded values ("about 200 m")
    check(f"baseline {e} {k}", abs(baseline[e][k] - v) <= tol, f"{baseline[e][k]} vs notebook text {v}")
check("tracts = 408", len(tr) == 408, f"({len(tr)})")
check("stops = 4,784", len(st) == 4784, f"({len(st):,})")
check("priority blocks = 39", int(bl.priority.sum()) == 39, f"({int(bl.priority.sum())})")
check("routes: 65 lines", rt.route.nunique() == 65, f"({rt.route.nunique()} routes, {len(rt)} route × direction)")
total = 0
for p in sorted(WEB.iterdir()):
    if p.is_file() and p.name != ".gitkeep":
        total += mb(p)
        check(f"size {p.name}", mb(p) < MAX_FILE_MB, f"{mb(p):.2f} MB")
check("data/web total", total < MAX_TOTAL_MB, f"{total:.2f} MB")
print(f"\nblocks: {notes['blocks']}")
print(f"routes: {notes['routes']}")
print("\nNEW NUMBER — share of night-shift commuters within 800 m (network) of a stop:")
for e, w in MAIN_W.items():
    print(f"  {e:5s} ({w}): day {coverage[e]['day']:.2f}%  all night routes {coverage[e]['night']:.2f}%  "
          f"OWL only (B1/L1 OWL, {coverage['stops']['owl']} stops) {coverage[e]['owl']:.2f}%")
print("\nALL CHECKS PASSED" if ok else "\nSOME CHECKS FAILED")
