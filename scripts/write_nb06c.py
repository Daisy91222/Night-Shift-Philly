"""Generate notebooks/06c_sensitivity.ipynb (creates it if missing). Usage: python write_nb06c.py <notebook path>"""
import json
import os
import sys
import uuid

path = sys.argv[1]
nb = json.load(open(path)) if os.path.exists(path) else {"metadata": {}, "nbformat": 4, "nbformat_minor": 5}
cells = []


def md(s):
    cells.append({"cell_type": "markdown", "id": uuid.uuid4().hex[:8], "metadata": {}, "source": s.strip("\n")})


def code(s):
    cells.append({"cell_type": "code", "execution_count": None, "id": uuid.uuid4().hex[:8], "metadata": {},
                  "outputs": [], "source": s.strip("\n")})


md("""

# Step 6c: sensitivity

**Purpose:** The findings of steps 4–6b rest on modelling choices, above all how many nearby stops a commuter considers and how
waiting time is counted. Do they hold when those choices change?

**Method:** One parameter is changed at a time: 5 or 10 candidate stops instead of 3, a delay of the full headway instead of half,
or a delay capped at 30 minutes. Steps 4, 5b, 6 and the step 6b main model are re-run for every variant, and each variant is
compared with the baseline on access time, the change under every scenario, the order of the scenarios, the odds ratios and the
overlap of the hotspot tracts.
""")
code("""
import sys
import time
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import json

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from config import OUT
from src import corridors, network, regression, scenarios, sensitivity

MAIN = ["headway_x2", "no_b1_owl", "no_l1_owl", "improve_tiers", "improve_cap15", "improve_top10"]
COST = ["trim_zero", "trim_greedy10", "trim_greedy20", "realloc10"]
LABEL = {"headway_x2": "Headways doubled", "no_b1_owl": "No B1 OWL", "no_l1_owl": "No L1 OWL", "improve_tiers": "30/60-min tiers",
         "improve_cap15": "Cap 15 min", "improve_top10": "Top 10 routes doubled", "trim_zero": "Drop no-rider routes",
         "trim_greedy10": "Least-loss cuts 10%", "trim_greedy20": "Least-loss cuts 20%", "realloc10": "Cuts reallocated"}
VLABEL = {"baseline": "Baseline", "cand_5": "5 candidate stops", "cand_10": "10 candidate stops",
          "delay_1x": "Delay = 1.0 × headway", "delay_cap30": "Delay capped at 30 min"}
VCOL = {"baseline": "#3d3d3a", "cand_5": "#5f9be0", "cand_10": "#1f5ba6", "delay_1x": "#eb6834", "delay_cap30": "#1baf7a"}
HOME_W = ["w_overnight", "w_evening", "w_total"]
WORK_W = [f"w_{k}" for k in config.WORK_VERSIONS]
MAIN_W = {"home": "w_total", "work": "w_pums"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})


def wmean(x, w):
    ok = x.notna()
    return (x[ok] * w[ok]).sum() / w[ok].sum()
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
nt = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
node_tract = gpd.sjoin(nodes[["node_id", "geometry"]], nt, predicate="within").set_index("node_id").tract_geoid

cost_specs = json.load(open(OUT["06_scenarios"]["specs"]))
for kw in cost_specs.values():
    if "headway_upgrade" in kw:
        kw["headway_upgrade"] = {(r, d): h for r, d, h in kw["headway_upgrade"]}
SPECS = {**{n: config.SCENARIOS[n] for n in MAIN}, **cost_specs}
acs = regression.acs_tracts()
print(f"{len(SPECS)} scenarios × {len(config.SENS_VARIANTS)} variants")
""")

md("""
## 2. Run every variant

| Variant | Parameter | Baseline | Why test it |
|---|---|---|---|
| `cand_5`, `cand_10` | candidate stops per node | 3 nearest | a slow route at the nearest stops can hide a faster one a little farther away (step 6 limitations) |
| `delay_1x` | schedule delay | 0.5 × headway | riders who arrive without checking the timetable can wait up to a full headway |
| `delay_cap30` | schedule delay cap | none | on long-headway routes, riders time their trip, so the delay may not grow without limit |

Scenarios: the six main ones (doubled headways, no B1 OWL, no L1 OWL, 30/60-min tiers, cap 15 min, top 10 routes doubled) and the
four cost-saving ones with the route lists of step 6 kept unchanged.

Each variant re-runs the baseline and the ten scenarios (under a minute per variant).
""")
code("""
base, cmp = {}, {}
for v, ov in config.SENS_VARIANTS.items():
    t0 = time.time()
    base[v], cmp[v] = sensitivity.run_variant(net, stop_routes, demand, owl_stops, edges, el, sl, snodes, SPECS, ov)
    print(f"{v}: {(time.time() - t0) / 60:.1f} min")
""")
md("""
Check: the baseline variant must reproduce step 4 exactly.
""")
code("""
for e in ["home", "work"]:
    print(f"{e}: max difference from step 4 access_min "
          f"{(base['baseline'][e].access_min - demand[e][0].access_min).abs().max():.2e} min")
""")

md("""
## 3. Results per variant
""")
code("""
KIND = {n: "linear" if n == "headway_x2" else "binomial" for n in SPECS}
rows = []
for v in config.SENS_VARIANTS:
    tt = scenarios.tract_table(cmp[v], node_tract, MAIN_W).query("end == 'home'")
    tt = tt.assign(n=tt.commuters, share=tt.affected / tt.commuters).merge(acs, on="tract_geoid", how="left")
    served = tt.groupby("tract_geoid").mean_d_access_min.apply(lambda x: x.notna().any())
    tt = tt[tt.tract_geoid.isin(served[served].index)]
    q = regression.quartile(tt.drop_duplicates("tract_geoid").set_index("tract_geoid").car_free)
    tt["car_free_q"] = tt.tract_geoid.map(q)
    b_h, b_w = base[v]["home"], base[v]["work"]
    for n in SPECS:
        dh, dw = cmp[v][(n, "home")], cmp[v][(n, "work")]
        y = "mean_d_access_min" if KIND[n] == "linear" else "share"
        d = tt[tt.scenario == n]
        r = regression.run_regression(d, y, "car_free_q", KIND[n]) if n in MAIN else None  # the cost-saving cuts affect almost no one
        rows.append({"variant": v, "scenario": n,
                     "base_home_access_min": wmean(b_h.access_min, b_h.w_total),
                     "base_work_access_min": wmean(b_w.access_min, b_w.w_pums),
                     "base_home_poorly_lit_walk_m": wmean(b_h.poorly_lit_walk_m, b_h.w_total),
                     "d_home_access_min": wmean(dh.d_access_min, dh.w_total),
                     "d_work_access_min": wmean(dw.d_access_min, dw.w_pums),
                     "home_affected_%": 100 * (dh.affected * dh.w_total).sum() / dh.w_total.sum(),
                     "home_fallback_gain_%": 100 * (dh.fallback_gain * dh.w_total).sum() / dh.w_total.sum(),
                     "q4_vs_q1": np.nan if r is None else r.set_index("quartile").estimate.get(4, np.nan),
                     "q4_vs_q1_method": None if r is None else r.method.iloc[0]})
results = pd.DataFrame(rows)
results.pivot(index="variant", columns="scenario", values="d_home_access_min")[MAIN + COST].rename(columns=LABEL).round(1)
""")
md("""
Share of home-end commuters whose nearby stops all lost service and who found a faster stop farther away (counted as no change in
step 6):
""")
code("""
results.pivot(index="variant", columns="scenario", values="home_fallback_gain_%")[["trim_greedy10", "trim_greedy20", "realloc10"]] \\
    .rename(columns=LABEL).round(1)
""")
md("""
**Figure 6I.** Baseline outputs under each variant: mean access time (home and work ends) and mean poorly lit walk (home end).
""")
code("""
b = results.drop_duplicates("variant").set_index("variant")
COLS = {"base_home_access_min": "Access time, home end (min)", "base_work_access_min": "Access time, work end (min)",
        "base_home_poorly_lit_walk_m": "Poorly lit walk, home end (m)"}
V = list(config.SENS_VARIANTS)[1:]
fig, axs = plt.subplots(1, 3, figsize=(16, 3.8), sharey=True)
for ax, (c, t) in zip(axs, COLS.items()):
    dv = (b.loc[V, c] - b.loc["baseline", c]).round(1) + 0.0
    y = np.arange(len(V))[::-1]
    ax.barh(y, dv, color=[VCOL[v] for v in V], height=0.6)
    for yi, (v, d) in zip(y, dv.items()):
        ax.text(d, yi, f" {b.loc[v, c]:.1f} ({d:+.1f}) ", va="center", ha="left" if d >= 0 else "right", fontsize=9)
    ax.axvline(0, color="0.3", lw=1)
    ax.set_yticks(y, [VLABEL[v] for v in V])
    ax.set_title(f"{t}\\nbaseline {b.loc['baseline', c]:.1f}", fontsize=10.5)
    ax.set_xticks([]); ax.spines["bottom"].set_visible(False)
    lim = dv.abs().max() * 1.8 or 1
    ax.set_xlim(-lim, lim)
fig.suptitle("Figure 6I. Change from the baseline in the baseline outputs, one parameter at a time")
fig.tight_layout(rect=(0, 0, 1, 0.9))
""")
md("""
**The access level depends on the assumptions; the poorly lit walk barely does.**
- **More candidate stops** shorten mean access from 26.2 to 24.5 minutes (5 stops) and 22.9 (10 stops) at home, and from 22.7 to
  21.3 and 19.5 at work: some commuters walk a little farther to a more frequent route. They then walk slightly more on poorly lit
  streets (6.0 to 7.3 m on average), because the longer walks leave the lit main streets.
- **Counting the full headway as delay** nearly doubles access time (49.0 minutes at home), since waiting is most of the total.
- **Capping the delay at 30 minutes** saves about 2 minutes on average, all of it where the best nearby route runs less often than once an hour.
- So the absolute minutes in steps 4 and 6 should be read as "under the half-headway assumption"; the comparisons between places
  and scenarios below are what matter.
""")
md("""
**Figure 6J.** Mean change in access time per commuter under each scenario (home end), by variant.
""")
code("""
pv = results.pivot(index="scenario", columns="variant", values="d_home_access_min").loc[MAIN + COST, list(config.SENS_VARIANTS)]
fig, axs = plt.subplots(2, 5, figsize=(18, 7))
for ax, n in zip(axs.flat, MAIN + COST):
    y = pv.loc[n]
    x = np.arange(len(y))
    ax.bar(x, y.values, color=[VCOL[v] for v in y.index], width=0.7)
    for xi, val in zip(x, y.values):
        ax.text(xi, val, f"{val:.1f}", ha="center", va="bottom" if val >= 0 else "top", fontsize=8.5)
    ax.axhline(0, color="0.6", lw=0.8)
    ax.set_xticks([]); ax.set_yticks([]); ax.spines[["left", "bottom"]].set_visible(False)
    ax.set_title(LABEL[n], fontsize=10.5)
    lo, hi = min(0, y.min()), max(0, y.max())
    pad = 0.15 * max(hi - lo, 1)  # at least a 1-minute range, so near-zero changes stay flat
    ax.set_ylim(lo - pad, max(hi, lo + 1) + pad)
fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=VCOL[v], label=VLABEL[v]) for v in config.SENS_VARIANTS],
           loc="lower center", ncol=5, frameon=False, fontsize=9.5)
fig.suptitle("Figure 6J. Change in access time per commuter (min, home end), by scenario and variant")
fig.tight_layout(rect=(0, 0.05, 1, 0.95))
""")
md("""
**The direction and order of every scenario hold; the size changes with the waiting assumption.**
- **Candidate stops:** with 10 stops the cuts cost slightly more (B1 OWL 0.8 against 0.5 minutes) and the improvements save
  slightly less (30/60-min tiers 4.3 against 6.0), because commuters already reach the better routes nearby. The cost-saving
  result holds: the least-loss cuts still cost no access at 10% of trips and 0.1 minute at 20%.
- **The 3-stop artefact disappears with more stops:** the share of commuters who would have found a faster stop farther away after
  a cut falls from 2–6% to 0.1–0.5% with 10 stops, while the cuts still cost no access. So the zero-loss result is not produced
  by counting those gains as zero.
- **Full-headway delay** doubles every change (doubled headways 46 minutes, cap 15 min 31 minutes saved) without changing their order.
- **Delay capped at 30 minutes** shrinks doubled headways to 7.8 minutes: once long waits are capped, doubling an hourly route
  adds nothing. The improvements change less (30/60-min tiers 4.2, cap 15 min 13.8).
""")
md("""
Share of home-end commuters affected (or benefiting) and the step 6b odds ratio (doubled headways: difference in minutes), most
against least car-free quartile.
""")
code("""
pd.concat({"affected_%": results.pivot(index="variant", columns="scenario", values="home_affected_%"),
           "q4_vs_q1": results.pivot(index="variant", columns="scenario", values="q4_vs_q1")}, axis=1) \\
    .reindex(columns=MAIN + COST, level=1).rename(columns=LABEL, level=1).round(2).T
""")
md("""
**The equity findings of step 6b hold, with one exception.** In every variant the OWL cuts fall on the most car-free tracts (odds
ratios 13–365) and every improvement favours the least car-free ones (0.05–0.56). The exception is doubled headways under the
30-minute cap: the most car-free quartile then loses 2.3 minutes more than the least, instead of 3.5 minutes less. Car-free tracts sit
on frequent routes, whose waits keep growing when headways double, while the capped hourly routes in car-owning areas do not. The
step 6b finding that doubling hurts car-owning areas more therefore rests on the uncapped delay. The very large odds ratios for B1 OWL
swing widely (30 to 365) because almost no one in the least car-free quartile is affected; only their direction is meaningful.
""")

md("""
## 4. Hotspots and scenario order

**Tracked outputs:** mean baseline access time (home `w_total`, work `w_pums`); mean poorly lit walk; mean change in access per
scenario; share affected; the step 6b odds ratio (most against least car-free quartile); hotspots, the 10% of tracts with the
worst baseline access or the largest change under each scenario.

**Robust** when every hotspot set overlaps the baseline one with a Jaccard index of at least 0.6 and the six main scenarios keep
their order of severity.
""")
code("""
def tract_values(v):
    tt = scenarios.tract_table(cmp[v], node_tract, MAIN_W).query("end == 'home'")
    out = {"baseline access": base[v]["home"].assign(t=base[v]["home"].index.map(node_tract), x=lambda d: d.access_min * d.w_total,
                                                     ww=lambda d: d.w_total.where(d.access_min.notna()))
           .groupby("t")[["x", "ww"]].sum().pipe(lambda g: g.x / g.ww)}
    for n in MAIN + ["trim_greedy20", "realloc10"]:
        s = tt[tt.scenario == n].set_index("tract_geoid").mean_d_access_min
        out[LABEL[n]] = -s if n.startswith("improve") or n == "realloc10" else s  # hotspots = largest loss or largest gain
    return out


tv = {v: tract_values(v) for v in config.SENS_VARIANTS}
rows = []
for v in list(config.SENS_VARIANTS)[1:]:
    for m in tv["baseline"]:
        a, b2 = tv["baseline"][m], tv[v][m]
        rows.append({"variant": v, "measure": m, "jaccard": sensitivity.jaccard(sensitivity.top_set(a), sensitivity.top_set(b2)),
                     "spearman": pd.concat([a, b2], axis=1).dropna().corr("spearman").iloc[0, 1]})
hot = pd.DataFrame(rows)
order = {v: results[(results.variant == v) & results.scenario.isin(MAIN)].sort_values("d_home_access_min").scenario.tolist()
         for v in config.SENS_VARIANTS}
robust = pd.DataFrame({"min_jaccard": hot.groupby("variant").jaccard.min(),
                       "main_order_unchanged": {v: order[v] == order["baseline"] for v in hot.variant.unique()}})
robust["robust"] = (robust.min_jaccard >= config.SENS_JACCARD_MIN) & robust.main_order_unchanged
print("Baseline order of the six main scenarios (most saving to most loss):", [LABEL[n] for n in order["baseline"]])
display(hot.pivot(index="measure", columns="variant", values="jaccard").round(2))
display(hot.pivot(index="measure", columns="variant", values="spearman").round(2))
robust.round(2)
""")
md("""
**Five candidate stops and full-headway delay pass the robustness rule; ten stops and the 30-minute cap do not, for different
reasons.**
- **The order of the six main scenarios never changes:** cap 15 min saves the most, then 30/60-min tiers and top 10 routes doubled;
  of the cuts, no L1 OWL costs the least and doubled headways the most.
- **The OWL cut hotspots are stable everywhere** (Jaccard 0.82–1.00): the tracts that lose most are the same under every
  assumption.
- **With 10 candidate stops**, the hotspots of doubled headways and of the reallocation overlap less (Jaccard 0.48), but the ranking
  of all tracts barely moves (Spearman 0.74–0.97): tracts near the 10% cut-off swap in and out, while the overall pattern stays.
- **Under the 30-minute cap**, the doubled-headways hotspots move from the outer, hourly-route areas to the frequent corridors
  (Jaccard 0.00, Spearman −0.92), and the 30/60-min tiers hotspots shift too (0.40). Where doubling hurts most depends on whether
  long waits are capped; whether it hurts, and by how much compared with the other scenarios, does not.
""")

md("""
## 5. Save
""")
code("""
results.to_csv(OUT["06c_sensitivity"]["results"], index=False)
hot.merge(robust, left_on="variant", right_index=True).to_csv(OUT["06c_sensitivity"]["hotspots"], index=False)
print("saved")
""")

md("""
## 6. Conclusion

**The direction of every scenario and their ranking from best to worst hold under every assumption tested, so scenarios can be
compared by the change in mean access time; the minutes themselves depend on how waiting is counted, and where doubled headways
hurt most, and who bears it, depends on whether long waits are capped.**
""")
md("""
## 7. Limitations

- One parameter at a time: interactions (e.g. 10 stops and a capped delay together) are not tested.
- The waiting variants are still functions of the average headway; real timetables with uneven gaps would add more delay, most on
  routes with irregular service.
- The cost-saving route lists are kept from step 6, not re-derived under each variant.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
