"""Generate notebooks/06b_regression.ipynb (creates it if missing). Usage: python write_nb06b.py <notebook path>"""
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
# Step 6b: who bears the change

**Purpose:** Does the cost of a service cut, or the benefit of an improvement, fall disproportionately on tracts that depend more on
transit (more commuters without a car)?

**Input:** step 6 tract results (home end, `w_total`); ACS 2020–2024 tract tables (B08141 vehicles available; B17001 poverty;
B03002 race and ethnicity; B19013 median household income)

**Output:** `OUT['06b_regression']`: or_table (every model and quartile), continuous (correlations and the income vs distance
test per scenario), diagnostics (Moran's I of residuals, tracts used)

**Depends on:** step 6

**Method.**
- **Unit:** census tract, home end. n = night-shift commuters living in the tract. Tracts with no night stop within 1,600 m at
  baseline are reported separately and left out.
- **Main variable:** share of commuters with no vehicle (B08141), in quartiles across tracts; quartile 1 (lowest) is the reference.
- **Models** (the outcome follows each scenario's "affected" definition in step 6):
  - route cuts and improvements: share affected (or benefiting) per tract, grouped binomial GLM with logit link, weighted by n;
    estimates are odds ratios against quartile 1;
  - doubled headways: almost every commuter is affected, so the outcome is the mean added minutes per tract, weighted least
    squares; estimates are differences in minutes against quartile 1.
- **Supplementary models** replace car-free share with poverty, Black share, Hispanic share or median household income, one at a
  time, so that every estimate reads the same way (quartile 4 against quartile 1).
- **Continuous change:** the mean change in access minutes per tract against each measure, without quartiles: rank correlations,
  the change by income decile (to see whether it rises and then falls), and whether income still matters once distance to City
  Hall is known.
- **Diagnostics:** Moran's I of the residuals with queen contiguity; a model that cannot be fitted falls back to a descriptive ratio.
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
from esda.moran import Moran
from libpysal.weights import Queen
from statsmodels.stats.outliers_influence import variance_inflation_factor

import statsmodels.formula.api as smf

import config
from config import OUT
from src import regression

LABEL = {"headway_x2": "Headways doubled", "no_b1_owl": "No B1 OWL", "no_l1_owl": "No L1 OWL",
         "improve_tiers": "30/60-min tiers", "improve_cap15": "Cap 15 min", "improve_top10": "Top 10 routes doubled"}
KIND = {n: "linear" if n == "headway_x2" else "binomial" for n in LABEL}
OUTCOME = {n: "mean_d_access_min" if n == "headway_x2" else "share" for n in LABEL}
VARS = {"car_free": "No vehicle", "poverty": "Below poverty", "black": "Non-Hispanic Black", "hispanic": "Hispanic or Latino",
        "income_k": "Median household income"}
CONT = list(LABEL) + ["realloc10"]  # the continuous analysis also covers the cost-neutral reallocation
LABEL_C = {**LABEL, "realloc10": "Cuts reallocated"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})
""")

md("""
## 1. Tract table
""")
code("""
acs = regression.acs_tracts()
t6 = pd.read_parquet(OUT["06_scenarios"]["tracts"]).query("end == 'home'")
t6 = t6.assign(n=t6.commuters, share=t6.affected / t6.commuters)
no_stop = t6.groupby("tract_geoid").mean_d_access_min.apply(lambda x: x.isna().all())
print(f"Tracts with night-shift commuters: {t6.tract_geoid.nunique()}; with no night stop within 1,600 m at baseline (left out): "
      f"{no_stop.sum()} ({t6[t6.tract_geoid.isin(no_stop[no_stop].index)].drop_duplicates('tract_geoid').n.sum():,.0f} commuters)")
tr = t6[~t6.tract_geoid.isin(no_stop[no_stop].index)].merge(acs, on="tract_geoid", how="left")
base = tr.drop_duplicates("tract_geoid")
for v in VARS:
    q = regression.quartile(base.set_index("tract_geoid")[v])
    tr[v + "_q"] = tr.tract_geoid.map(q)
print(f"Tracts in the models: {base.tract_geoid.nunique()}; missing ACS values: {base[list(VARS)].isna().any(axis=1).sum()}")
# shares in %, income in thousand dollars
base[list(VARS)].describe().loc[["mean", "25%", "50%", "75%"]].mul([100, 100, 100, 100, 1]).round(1)
""")
md("""
Variance inflation factors of the five tract measures: all are below 3, so the measures are not strongly collinear. The
supplementary models still use one measure at a time so that every estimate reads simply as quartile 4 against quartile 1.
""")
code("""
X = base[list(VARS)].dropna().assign(const=1)
pd.Series({VARS[v]: variance_inflation_factor(X.to_numpy(), i) for i, v in enumerate(VARS)}, name="VIF").round(2).to_frame()
""")

md("""
## 2. Main models: car-free quartiles
""")
code("""
rows = []
for n in LABEL:
    for v in VARS:
        r = regression.run_regression(tr[tr.scenario == n], OUTCOME[n], v + "_q", KIND[n])
        rows.append(r.assign(scenario=n, variable=v))
ort = pd.concat(rows, ignore_index=True)
main = ort[ort.variable == "car_free"].assign(scenario=lambda d: d.scenario.map(LABEL))
main.pivot(index="scenario", columns="quartile", values="estimate").round(2).assign(method=main.groupby("scenario").method.first())
""")
code("""
main.assign(ci=main.apply(lambda r: f"{r.ci_low:.2f}–{r.ci_high:.2f}", axis=1), p=main.p.round(3))[
    ["scenario", "quartile", "estimate", "ci", "p", "method"]].round(2)
""")
md("""
**Figure 6E.** Outcome by car-free quartile, per scenario: share of commuters affected (cuts) or benefiting (improvements), and mean
added minutes when headways double.
""")
code("""
Q_COL = ["#8db5e8", "#5f9be0", "#2a78d6", "#143c70"]
fig, axs = plt.subplots(2, 3, figsize=(15, 7.5))
for ax, n in zip(axs.flat, LABEL):
    d = tr[tr.scenario == n]
    y = d.groupby("car_free_q").apply(lambda x: (x[OUTCOME[n]] * x.n).sum() / x.n.sum())
    if KIND[n] == "binomial":
        y = 100 * y
    ax.bar(y.index, y.values, color=Q_COL, width=0.7)
    for qx, v in y.items():
        ax.text(qx, v, f"{v:.1f}" + ("%" if KIND[n] == "binomial" else " min"), ha="center", va="bottom", fontsize=9)
    ax.set_xticks([1, 2, 3, 4], ["Q1\\nfewest\\ncar-free", "Q2", "Q3", "Q4\\nmost\\ncar-free"], fontsize=8.5)
    ax.set_yticks([]); ax.spines["left"].set_visible(False)
    ax.set_title(LABEL[n] + (" (benefit)" if n.startswith("improve") else ""), fontsize=11)
fig.suptitle("Figure 6E. Who is affected, by share of commuters without a car (tract quartiles, home end)")
fig.tight_layout(rect=(0, 0, 1, 0.95))
""")
md("""
**Cuts to the OWL lines fall on car-free tracts; across-the-board changes fall on car-owning ones.**
- **Removing B1 OWL or L1 OWL** affects 4.7% and 2.6% of commuters in the most car-free quartile against almost none in the least
  (odds ratios 245 and 15). Both lines run through dense, car-free neighbourhoods (North Philadelphia along Broad Street,
  Kensington and Frankford, West Philadelphia along Market Street), where many people depend on the one frequent night line.
- **Doubling headways** adds slightly less time in car-free tracts (20.9 against 24.4 minutes; 3.5 minutes less in quartile 4).
  Car-free neighbourhoods are served by more frequent routes, and doubling adds the most where headways were already long, in the
  car-owning outer neighbourhoods.
- **Every improvement helps car-owning tracts more.** The share of commuters saving 10 minutes or more falls from the least to the
  most car-free quartile under all three options: 30/60-min tiers 34% to 23% (odds ratio 0.56), cap 15 min 70% to 38%, top 10 routes doubled 33% to 3%. Car-free
  neighbourhoods already sit on the most frequent routes (often 30 minutes or better, which the tiers leave unchanged), so the minutes to
  gain are in the outer, car-owning areas with the longest waits; the top 10 routes also include the Northeast routes among the top 10.
""")

md("""
## 3. Supplementary models

Quartile 4 against quartile 1 for each measure, one measure per model.
""")
code("""
sup = ort[ort.quartile == 4].assign(scenario=lambda d: d.scenario.map(LABEL), variable=lambda d: d.variable.map(VARS))
sup.pivot(index="scenario", columns="variable", values="estimate")[list(VARS.values())].round(2)
""")
md("""
Poverty tells the same story as car ownership for the L1 OWL cut (odds ratio 38 for the poorest quartile): L1 OWL runs through some of
the city's poorest neighbourhoods. The 30/60-min tiers show no poverty gradient (odds ratio 1.0): its gains go mostly to the middle quartiles (35% of commuters
benefit, against 24% in the least and the most poor), the same rise and fall seen by income in section 4.
The Black share shows no extra burden from either cut (1.02 and 0.76). The Hispanic share is higher where L1 OWL and the top 10 routes
run (about 2). The richest income quartile is less exposed to the L1 OWL cut (odds ratio 0.35) and gains more from the 15-minute
cap and the top 10 routes (2.5 and 3.0); when headways double it adds 4 minutes more than in the poorest quartile.
""")

md("""
## 4. Continuous change and income

Quartiles show who is affected; here the outcome is the mean change in access minutes per tract (negative = faster), compared with
each measure directly.
""")
code("""
geo = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
ch = gpd.GeoSeries.from_xy([config.CITY_HALL_LONLAT[0]], [config.CITY_HALL_LONLAT[1]], crs=4326).to_crs(geo.crs).iloc[0]
km = pd.Series(geo.centroid.distance(ch).to_numpy() / config.FT_PER_M / 1000, index=geo.tract_geoid)
dec = pd.qcut(base.set_index("tract_geoid").income_k, 10, labels=False) + 1
tr["km"], tr["income_d"] = tr.tract_geoid.map(km), tr.tract_geoid.map(dec)
c = tr[tr.scenario.isin(CONT)].dropna(subset=["mean_d_access_min"])
rho = pd.DataFrame({VARS[v]: {LABEL_C[n]: c[c.scenario == n][[v, "mean_d_access_min"]].corr("spearman").iloc[0, 1] for n in CONT}
                    for v in VARS})
print("Spearman rank correlation of the mean change in access minutes with each measure (positive = slower where the measure is higher)")
rho.round(2)
""")
md("""
**Taken one at a time, no tract measure explains much:** every rank correlation lies between −0.2 and 0.4. The strongest are the
B1 OWL cut with car-free share (0.37); the top 10 routes with Black share (0.30: tracts with more Black residents save less,
probably because most of the doubled routes run through the Northeast); and the L1 OWL cut with poverty (0.21) and income (−0.18):
the poorer the tract, the more it loses. Who gains or loses depends mostly on where the routes run.
""")
md("""
**Figure 6H.** Mean change in access time per commuter by tract income decile (home end; negative = faster), and the median
distance of each decile from City Hall.
""")
code("""
COL = {"headway_x2": "#6f6e69", "no_b1_owl": "#eb6834", "no_l1_owl": "#eb6834", "improve_tiers": "#2a78d6",
       "improve_cap15": "#2a78d6", "improve_top10": "#2a78d6", "realloc10": "#c43d8f"}
by_dec = c.groupby(["scenario", "income_d"]).apply(lambda x: (x.mean_d_access_min * x.n).sum() / x.n.sum()).unstack()
dmeta = base.assign(income_d=base.tract_geoid.map(dec), km=base.tract_geoid.map(km)).groupby("income_d")[["income_k", "km"]].median()
fig, axs = plt.subplots(2, 4, figsize=(17, 7.5), sharex=True)
for ax, n in zip(axs.flat, CONT):
    y = by_dec.loc[n]
    ax.plot(y.index, y.values, color=COL[n], lw=2, marker="o", ms=6)
    ax.axhline(0, color="0.8", lw=0.8)
    ax.set_title(LABEL_C[n] + (" (min saved < 0)" if n.startswith("improve") or n == "realloc10" else ""), fontsize=10.5)
ax = axs.flat[-1]
ax.plot(dmeta.index, dmeta.km, color="0.3", lw=2, marker="o", ms=6)
ax.set_title("Distance from City Hall (km)", fontsize=10.5)
for ax in axs[1]:
    ax.set_xticks(range(1, 11), [f"{i:.0f}\\n${v:.0f}k" if i in (1, 5, 10) else f"{i:.0f}" for i, v in dmeta.income_k.items()], fontsize=8.5)
    ax.set_xlabel("Income decile (median income)", fontsize=9)
for ax in axs[:, 0]:
    ax.set_ylabel("Change in access time (min)", fontsize=9)
fig.suptitle("Figure 6H. Change in access time by tract income decile (home end)")
fig.tight_layout(rect=(0, 0, 1, 0.95))
""")
code("""
by_dec.loc[CONT].rename(index=LABEL_C).round(1).pipe(lambda d: pd.concat([d, dmeta.T.round(1).rename(
    index={"income_k": "median income ($k)", "km": "km from City Hall"})]))
""")
md("""
**The gains of every improvement rise and then fall with income.** Under the 30/60-min tiers and the reallocation, tracts in the
fifth to ninth deciles ($60–100k) save 6–8 minutes, against 2–6 in the poorest three deciles and about 4 in the richest; the
15-minute cap follows the same shape (16–18 against 13–15 minutes). The distance panel has the same shape: the richest deciles lie
2–4 km from City Hall, in and around Center City, where night routes are already frequent; the poorest lie 6–7 km out, in North and
West Philadelphia, also on fairly frequent routes; the middle deciles lie 8–11 km out, in the Northeast and Northwest, where night
buses come least often. Doubled headways mirror this, adding the most time in the middle deciles. The OWL cuts fall most on the
poorest deciles, most clearly for L1 OWL (1.1 minutes per commuter in the poorest decile against 0.0–0.2 from the fourth up); B1 OWL
also reaches the richest decile, as Broad Street runs through Center City.
""")
md("""
Does income matter once distance to City Hall is known? Each scenario's tract change is fitted on income (with a squared term, so
it can rise and fall), on distance (also squared), and on both, weighted by commuters; R² is the share of variation between tracts
each explains, and the p-value tests whether income adds anything to distance.
""")
code("""
rows = []
for n in CONT:
    d = c[c.scenario == n].dropna(subset=["income_k", "km"])
    f = lambda rhs: smf.wls("mean_d_access_min ~ " + rhs, data=d, weights=d.n).fit()
    m_inc, m_km = f("income_k + I(income_k ** 2)"), f("km + I(km ** 2)")
    m_both = f("income_k + I(income_k ** 2) + km + I(km ** 2)")
    rows.append({"scenario": LABEL_C[n], "r2_income": m_inc.rsquared, "r2_distance": m_km.rsquared, "r2_both": m_both.rsquared,
                 "p_income_given_distance": m_both.compare_f_test(m_km)[1]})
geo_test = pd.DataFrame(rows).set_index("scenario")
geo_test.round(3)
""")
md("""
**Income still matters once distance is known, but together they explain little.** Income and distance explain 6–14% of the
differences between tracts in most scenarios (35% for the top 10 routes, almost all of it distance). Adding income to distance
improves the fit in five of seven scenarios (p ≤ 0.006), but not for the B1 OWL cut or the top 10 routes, which follow geography
alone. So the rise and fall is partly the ring around Center City and partly something income picks up beyond it, probably which
side of the city a tract lies on (the Northeast against North Philadelphia at the same distance). Most of the variation comes from
which routes pass each tract.
""")

md("""
## 5. Diagnostics

Moran's I of the Pearson (GLM) or plain (WLS) residuals of the main models, with queen contiguity between tracts. A significant
positive value means affected tracts cluster beyond what the car-free quartiles explain, so the p-values above are optimistic.
""")
code("""
diag = []
for n in LABEL:
    d = tr[tr.scenario == n].dropna(subset=[OUTCOME[n], "car_free_q"])
    r = regression.run_regression(d, OUTCOME[n], "car_free_q", KIND[n])
    m = r.attrs.get("model")
    if m is None:
        diag.append({"scenario": LABEL[n], "tracts": len(d), "moran_i": np.nan, "moran_p": np.nan})
        continue
    res = pd.Series(m.resid_pearson if KIND[n] == "binomial" else m.resid, index=d.index)
    g = geo.merge(d.assign(res=res)[["tract_geoid", "res"]], on="tract_geoid")
    w = Queen.from_dataframe(g, use_index=False, silence_warnings=True)
    mi = Moran(g.res.to_numpy(), w, permutations=999)
    diag.append({"scenario": LABEL[n], "tracts": len(d), "moran_i": mi.I, "moran_p": mi.p_sim})
diag = pd.DataFrame(diag)
diag.round(3)
""")
md("""
Residuals are clearly clustered in space for every model (Moran's I 0.24–0.49, p = 0.001): who is affected depends on where the
routes run, not only on how car-free a tract is. The direction of the effects is clear from the shares in figure 6E, but the
p-values and confidence intervals above are too narrow, and the very large odds ratios for B1 OWL mainly reflect that almost no one
in the least car-free quartile rides it.

""")

md("""
## 6. Save
""")
code("""
ort.to_csv(OUT["06b_regression"]["or_table"], index=False)
diag.to_csv(OUT["06b_regression"]["diagnostics"], index=False)
rho.join(geo_test).rename_axis("scenario").to_csv(OUT["06b_regression"]["continuous"])
print("saved")
""")
md("""
## 7. Conclusion

**Cutting an OWL line would fall on the most car-free and poorest neighbourhoods, while every frequency improvement modelled helps
the outer, car-owning neighbourhoods more, because car-free neighbourhoods already have the most frequent night service; for
transit-dependent riders, keeping the OWL lines matters more than adding trips elsewhere. Across incomes, the gains of every
improvement rise and then fall: middle-income outer neighbourhoods gain the most, the poorest and the richest the least.**
""")
md("""
## 8. Limitations

- Tract shares are ecological: they describe places, not the individual night-shift commuters in them.
- ACS shares cover all commuters (car-free) or all residents (poverty, race), not night-shift workers alone.
- Route-cut outcomes are driven by geography (who lives along Broad Street or the Market–Frankford corridor), which the quartiles
  only partly capture; residual clustering (section 5) is a sign of this.
- Distance to City Hall is a simple ring measure: it does not separate the Northeast from North Philadelphia at the same distance.
- Median household income is missing for 28 of the 397 tracts in the models (ACS suppression), so the income results use fewer tracts.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
