"""Generate notebooks/04b_od_connectivity.ipynb (rewrites all cells; creates the notebook if missing).
Usage: python write_nb04b.py <notebook path>"""
import json
import sys
import uuid
from pathlib import Path

path = Path(sys.argv[1])
nb = json.load(open(path)) if path.exists() else {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
cells = []


def md(s):
    cells.append({"cell_type": "markdown", "id": uuid.uuid4().hex[:8], "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "execution_count": None, "id": uuid.uuid4().hex[:8], "metadata": {},
                  "outputs": [], "source": s.strip("\n")})


md("""
# Step 4b: OD connectivity check

**Purpose:** Step 4 measures access to the nearest usable night route, not to where the worker is going. This step uses LODES
origin–destination flows as a route-topology check: for each night-shift commuting flow, can a night route near home reach the
workplace directly, or with one transfer? Timetable coordination, direction and in-vehicle time are not modelled.

**Input:** LODES OD (Pennsylvania main file, JT00); step 1 night shares by OD industry group; step 2 work blocks and block → node
lookup; step 3 night stop × route table and stops; step 4 chosen routes and candidates

**Output:** `OUT['04b_od']`: flows (home tract × work block × class), tract_connectivity, summary, route_adj, outside_city

**Depends on:** steps 1, 2, 3, 4

**Classes** (each flow takes the first that holds):

| Class | Rule |
| --- | --- |
| E | no night stop within 1,600 m at the home node or anywhere in the work block |
| A | the home node's chosen route (step 4) serves the work block |
| B | another candidate route at the home node serves the work block (direct, but not the chosen one) |
| C | a home candidate route and a work candidate route are transferable (shared stop or stops within 100 m) |
| D | none of the above |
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
from src import od as odm

plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})
PHL = config.STATE_FIPS + config.COUNTY_FIPS
""")
md("""
## 1. Night-shift OD flows

Only pairs with both ends in Philadelphia are kept. Night flow = SI01·p_SI01 + SI02·p_SI02 + SI03·p_SI03 (step 1). Each work block is
then scaled so its inflow equals its step 2 work-end count (pums): OD supplies where workers come from, step 2 supplies how many there
are. Flows are split to home nodes with the step 2 block → node allocation.
""")
code("""
od_all = pd.read_csv(config.RAW / "lodes" / f"pa_od_main_{config.OD_JOB_TYPE}_{config.LODES_YEAR}.csv.gz",
                     dtype={"h_geocode": str, "w_geocode": str})
wac = pd.read_csv(config.RAW / "lodes" / f"pa_wac_S000_{config.OD_JOB_TYPE}_{config.LODES_YEAR}.csv.gz",
                  dtype={"w_geocode": str}).set_index("w_geocode")
h_in, w_in = od_all.h_geocode.str.startswith(PHL), od_all.w_geocode.str.startswith(PHL)
od = od_all[h_in & w_in]
phl_jobs = wac.C000[wac.index.str.startswith(PHL)].sum()

# Cross-boundary shares: who holds Philadelphia jobs, and where Philadelphia residents work (LODES, all jobs)
outside = pd.DataFrame([
    {"measure": "Philadelphia jobs held by Philadelphia residents", "jobs": od.S000.sum()},
    {"measure": "Philadelphia jobs held by residents of other PA counties", "jobs": od_all.S000[w_in & ~h_in].sum()},
    {"measure": "Philadelphia jobs held by residents of other states (WAC − PA main)", "jobs": phl_jobs - od_all.S000[w_in].sum()},
    {"measure": "Philadelphia residents working elsewhere in PA", "jobs": od_all.S000[h_in & ~w_in].sum()},
])
outside["share_of_phl_jobs_%"] = (100 * outside.jobs / phl_jobs).where(outside.index < 3).round(1)
outside
""")
code("""
si = pd.read_csv(OUT["01_profile"]["si_night_share"])
work_blocks = pd.read_parquet(OUT["02_place"]["work_blocks"])
lookup = pd.read_parquet(OUT["02_place"]["block_nodes"])
flows = odm.night_od_flows(od, si, work_blocks, lookup)

no_od = work_blocks[(work_blocks.w_pums > 0) & ~work_blocks.block_geoid.isin(od.w_geocode)]
print(f"{len(od):,} OD pairs inside the city; {len(flows):,} home node × work block flows carrying {flows.flow.sum():,.0f} "
      f"night-shift workers (step 2 total {work_blocks.w_pums.sum():,.0f})")
print(f"Work blocks with night-shift workers but no OD record: {len(no_od)} ({no_od.w_pums.sum():,.0f} workers, "
      f"{no_od.w_pums.sum() / work_blocks.w_pums.sum():.2%}); they are left out")
""")
md("""
## 2. Route sets and transfer table

R(h) is the home node's set of step 4 candidate routes; R(w) is the union of candidate routes over all nodes of the work block. Two
night routes are transferable if they share a stop or each has a stop within 100 m straight-line distance of the other.
""")
code("""
stop_routes = pd.read_parquet(OUT["03_service"]["stop_routes"])
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"])
route_adj = odm.route_adjacency(stop_routes, owl_stops)
n_routes = stop_routes.route_short_name.nunique()
print(f"{len(route_adj) // 2} transferable route pairs among {n_routes} night routes; "
      f"median route connects to {route_adj.groupby('r1').size().median():.0f} others")
assert ((route_adj.r1 == "B1 OWL") & (route_adj.r2 == "L1 OWL")).any(), "B1 OWL and L1 OWL are not transferable"
print("B1 OWL and L1 OWL are transferable.")
""")
md("""
## 3. Connectivity classes
""")
code("""
home = pd.read_parquet(OUT["04_access"]["home"])
cand_home = pd.read_parquet(OUT["04_access"]["candidates_home"])
cand_work = pd.read_parquet(OUT["04_access"]["candidates_work"])
flows = odm.od_connectivity(flows, home[["node_id", "route_short_name"]], cand_home, cand_work, lookup, route_adj)
flows["home_tract"] = flows.h_geocode.str[:11]

summary = flows.groupby("category").flow.sum().rename("night_workers").to_frame()
summary["share_%"] = 100 * summary.night_workers / summary.night_workers.sum()
summary.insert(0, "class", summary.index.map(odm.CLASSES))
print(f"Direct (A + B): {summary.loc[['A', 'B'], 'share_%'].sum():.1f}%; "
      f"at most one transfer (A + B + C): {summary.loc[['A', 'B', 'C'], 'share_%'].sum():.1f}%")
summary.round(1)
""")
md("""
## 4. Figures

**Figure 4b-A.** How night-shift commuting flows inside Philadelphia connect on the night network.
""")
code("""
SEG = {"A": "#143c70", "B": "#2a78d6", "C": "#8db5e8", "D": "#d6d5d0", "E": "#a5a49e"}
SHORT = {"A": "Chosen route", "B": "Other route", "C": "One transfer", "D": "Not connected", "E": "No stop"}
fig, ax = plt.subplots(figsize=(10, 2.2))
left = 0
for k, v in summary["share_%"].items():
    ax.barh(0, v, 0.6, left=left, color=SEG[k], ec="white", lw=1.5)
    if v > 6:
        ax.text(left + v / 2, 0, f"{SHORT[k]}\\n{v:.0f}%", ha="center", va="center", fontsize=9, fontweight="bold",
                color="white" if k in "AB" else "0.1")
    left += v
ax.set_xlim(0, 100)
ax.set_axis_off()
ax.legend(handles=[Patch(color=SEG[k], label=f"{k} · {odm.CLASSES[k]}") for k in SEG], ncol=3, frameon=False,
          loc="upper center", bbox_to_anchor=(0.5, 0), fontsize=9)
ax.set_title("Can a night route near home reach the workplace?")
fig.tight_layout()
""")
md("""
**Figure 4b-B.** Share of each home tract's night-shift flows that reach the workplace directly or with one transfer (classes A–C).
LODES home locations are noise-infused, so results are shown by home tract, not block.
""")
code("""
tc = flows.pivot_table(index="home_tract", columns="category", values="flow", aggfunc="sum", fill_value=0)
tc["total"] = tc.sum(axis=1)
tc["connected_%"] = 100 * tc[["A", "B", "C"]].sum(axis=1) / tc.total
tc["direct_%"] = 100 * tc[["A", "B"]].sum(axis=1) / tc.total

tracts = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
v = tracts.tract_geoid.map(tc["connected_%"])
RAMP, BREAKS = ["#d6e6f8", "#8db5e8", "#2a78d6", "#143c70"], [50, 65, 80]
LABELS = ["Under 50%", "50–65%", "65–80%", "80% or more"]
fig, ax = plt.subplots(figsize=(8, 9))
tracts.plot(ax=ax, color=[RAMP[i] if np.isfinite(x) else "#e9e8e4" for i, x in zip(np.digitize(v.fillna(0), BREAKS), v)],
            edgecolor="white", linewidth=0.3)
ax.set_axis_off()
ax.set_title("Night-shift flows reachable with at most one transfer, by home tract")
ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(RAMP, LABELS)] + [Patch(color="#e9e8e4", label="No flows")],
          title="Classes A–C", loc="lower right", frameon=False, fontsize=9);
""")
md("""
## 5. Validation

Class flows add up to the scaled total; every class A flow's chosen route really serves its work block; and a hand-picked pair: a
worker whose chosen route is L1 OWL, working at the largest health-care block south of City Hall that is served by B1 OWL but not
L1 OWL, should be class C (a transfer between the two Owl routes).
""")
code("""
assert np.isclose(summary.night_workers.sum(), flows.flow.sum())
chosen = home.set_index("node_id").route_short_name
rw = cand_work.merge(lookup[["block_geoid", "node_id"]]).groupby("block_geoid").route_short_name.agg(set)
a = flows[flows.category == "A"].drop_duplicates(["node_id", "w_geocode"]).sample(2000, random_state=1)
assert all(chosen[n] in rw[w] for n, w in zip(a.node_id, a.w_geocode))

# Spot check: the largest health-care block south of City Hall served by B1 OWL but not L1 OWL, and an L1 OWL rider
city_hall_y = gpd.GeoSeries(gpd.points_from_xy([-75.1636], [39.9524]), crs=config.CRS_WGS84).to_crs(config.CRS).y.iloc[0]
node_y = gpd.read_parquet(OUT["00_network"]["nodes"]).set_index("node_id").y
block_y = lookup.assign(y=lookup.node_id.map(node_y)).groupby("block_geoid").y.mean()
ok = [w for w, r in rw.items() if "B1 OWL" in r and "L1 OWL" not in r and block_y.get(w, np.inf) < city_hall_y]
hosp = wac.loc[wac.index.intersection(ok), "CNS16"].idxmax()
rh = cand_home.groupby("node_id").route_short_name.agg(set)
rider = next(n for n in chosen[chosen == "L1 OWL"].index if not (rh[n] & rw[hosp]))
test = odm.od_connectivity(pd.DataFrame({"node_id": [rider], "h_geocode": ["-"], "w_geocode": [hosp], "flow": [1.0]}),
                           home[["node_id", "route_short_name"]], cand_home, cand_work, lookup, route_adj)
print(f"Work block {hosp} ({wac.CNS16[hosp]:,} health-care jobs) routes: {sorted(rw[hosp])}")
print(f"Home node {rider} routes: {sorted(rh[rider])}; class = {test.category.iloc[0]}")
assert test.category.iloc[0] == "C"
s = owl_stops.set_index("stop_id")
l1 = s.loc[stop_routes.stop_id[stop_routes.route_short_name == "L1 OWL"].unique()]
b1 = s.loc[stop_routes.stop_id[stop_routes.route_short_name == "B1 OWL"].unique()]
pairs = gpd.sjoin(l1[["stop_name", "geometry"]], b1[["stop_name", "geometry"]].assign(
    geometry=b1.buffer(config.m_to_ft(config.TRANSFER_RADIUS_M))), predicate="within")
print("Transfer points between L1 OWL and B1 OWL:", sorted(set(pairs.stop_name_left)))
""")
md("""
## 6. Save
""")
code("""
(flows.groupby(["home_tract", "w_geocode", "category"], as_index=False).flow.sum()
 .to_parquet(OUT["04b_od"]["flows"]))
tc.reset_index().to_parquet(OUT["04b_od"]["tract_connectivity"])
summary.rename_axis("category").reset_index().to_csv(OUT["04b_od"]["summary"], index=False)
route_adj.to_csv(OUT["04b_od"]["route_adj"], index=False)
outside.to_csv(OUT["04b_od"]["outside_city"], index=False)
for f in OUT["04b_od"].values():
    print(f.name, f"{f.stat().st_size / 1e6:.1f} MB")
""")

md("""
## 7. Summary

**Flows (section 1).** LODES links 47,353 of the 47,427 work-end night-shift workers (step 2) to home blocks inside Philadelphia; 675
small work blocks with no OD record (0.15% of workers) are left out. Only 52% of Philadelphia jobs are held by city residents (35% by
residents of other Pennsylvania counties, 13% by residents of other states). Because each work block is scaled to its full step 2
count, the flows assume that night-shift workers who live outside the city have the same origins inside the city as those who live in
it; this check covers trips within the city only.

**Most night trips need a transfer (section 3, figure 4b-A).** For 13% of night-shift flows the route a worker uses at home (step 4)
also serves the workplace, and for another 3.5% a different nearby night route does, so 16.5% can ride straight through. 52.7% can
reach work with one transfer between night routes. 26.7% cannot reach work with at most one transfer, and 4.1% have no night stop at
one end. With night headways of 30 to 100 minutes (step 3), a transfer can add most of an hour, so the one-transfer trips are possible
on the map but slow in practice.

**Where (figure 4b-B).** Connectivity is highest in Center City, South Philadelphia, North Philadelphia along Broad Street and West
Philadelphia near Market Street, where 80% or more of flows reach work with at most one transfer. It is lowest in the northwest, at
the edges of the far Northeast and in the southwest, where fewer than half to two thirds of flows do.

**Validation (section 5).** Class flows add up to the total; sampled class A flows all have their chosen route at the workplace; and
an L1 OWL rider working at a health-care block served only by B1 OWL is class C, with the transfer at 15th and Market Streets.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
