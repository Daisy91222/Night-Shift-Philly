"""Generate notebooks/01_profile.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb01.py <notebook path>"""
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
# Step 1: commuter profile (PUMS)

**Purpose:** Describe who Philadelphia's night-shift commuters are and how they get to work, compared with daytime commuters;
compute the citywide parameters step 2 needs and the work-end industry night shares p̃ₖ.

**Input:** PUMS 2020–2024 5-year Pennsylvania person and housing records and data dictionary; 2020 tract → PUMA relationship file;
ATUS national night shares (for comparison only)

**Output:** `OUT['01_profile']`:
- profile: profile table for night / overnight / evening / day, with each night group's difference from day (all with standard errors)
- params: JSON with `p_evening`, night bus share, car-free multiplier, etc.
- industry_share: CNS, name, n, p, se, p_tilde, share of night workers
- puma_night: night-shift commuter estimates per PUMA
- departure_time, carfree_mode, commute_time: data behind figures A, F and E
- si_night_share: night share per LODES OD industry group SI01–03 (for step 04b)

**Depends on:** nothing (can run in parallel with step 0)

**Units:** tables and figures in this notebook show shares as percentages (standard errors too; differences are in percentage points).
Saved files keep shares as 0–1 fractions, because later steps multiply by them (e.g. B08302_015 × `p_evening`, LODES jobs × p̃ₖ).

**Figures:** A departure times · C how night-shift commuters differ (by overnight / evening group, B) · F how car-free commuters get to work ·
E commute time · D industry night shares; plus figures for selected findings in sections 4 and 5. Section 14 summarizes the findings.
""")
code("""
import json
import sys
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter

import config
from config import OUT
from src import pums

# One color per group in every figure. Blue, orange and green are the first three slots of the validated reference palette;
# day is a light gray that stays distinguishable from green for color-blind readers (a mid gray such as #9b9a96 does not)
COLORS = {"night": "#2a78d6", "overnight": "#eb6834", "evening": "#1baf7a", "day": "#bdbcb7"}
LABELS = {"night": "All night shift", "overnight": "Overnight (leave 0:00–4:59)",
          "evening": "Evening (leave 16:00–20:59)", "day": "Day"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "0.92", "axes.axisbelow": True})


def as_pct(df, cols):
    \"\"\"Display copy with share columns × 100; saved files keep 0–1 shares.\"\"\"
    return df.assign(**{c: df[c] * 100 for c in cols})
""")
md("""
## 1. Read and merge

Person and housing records are merged on `SERIALNO`; household income is converted to 2024 dollars with `ADJINC`; `NAICSP` is mapped to
the 20 LODES CNS industries. Military records and people who have not worked in the last 5 years have no industry.
""")
code("""
dd = pd.read_csv(config.RAW / "pums" / f"PUMS_Data_Dictionary_{config.PUMS_YEAR - 4}-{config.PUMS_YEAR}.csv",
                 header=None, names=range(7), dtype=str)
pcols = ["SERIALNO", "PUMA", "POWSP", "POWPUMA", "JWDP", "JWAP", "JWTRNS", "JWMNP", "NAICSP",
         "AGEP", "SEX", "RAC1P", "HISP", "POVPIP", "ADJINC"] + pums.WEIGHTS
p = pums.read_pums("p", pcols).merge(pums.read_pums("h", ["SERIALNO", "VEH", "HINCP"]),
                                     on="SERIALNO", how="left", validate="m:1")
num = pums.WEIGHTS + ["AGEP", "POVPIP", "ADJINC", "VEH", "HINCP", "JWMNP"]
p[num] = p[num].apply(pd.to_numeric)
p["hh_income"] = p.HINCP * p.ADJINC / 1e6
p["CNS"] = pums.naicsp_to_cns(p.NAICSP)
print(f"{len(p):,} person records")
""")
md("""
## 2. Time-window codes

`JWDP` (departure) and `JWAP` (arrival) are banded codes. Bands are 5 minutes wide in the morning peak, 10 minutes during the day and
30 minutes at night; codes are selected by the start of each band. Every window boundary falls exactly on a band boundary.
""")
code("""
bands = pums.time_bands(dd, "JWDP")
assert bands.start.iloc[0] == 0 and bands.end.iloc[-1] == 1440 and (bands.start.iloc[1:].to_numpy() == bands.end.iloc[:-1].to_numpy()).all()

night_dep = pums.codes_in_window(dd, "JWDP", "00:00", "05:00")   # overnight-shift departure, matches B08302_002
eve_dep = pums.codes_in_window(dd, "JWDP", *config.EVENING_DEPART)  # evening-shift departure 16:00–21:00
pm_dep = pums.codes_in_window(dd, "JWDP", "16:00", "24:00")      # departure after 4 p.m., matches B08302_015
night_arr = pums.codes_in_window(dd, "JWAP", "00:00", "05:00")   # work-end overnight shift: arrival 00:00–04:59
print(f"JWDP: {len(bands)} bands, band widths {sorted(set(bands.end - bands.start))} min; "
      f"{len(night_dep)} overnight, {len(eve_dep)} evening, {len(pm_dep)} after-4-p.m. bands; JWAP: {len(night_arr)} overnight bands")
""")
md("""
## 3. Commuters and night-shift groups

Scope: commuters living in Philadelphia's 11 PUMAs with a departure time (excludes working from home). Groups by departure time,
the same definitions as the step 2 home end:

- **Overnight:** leave 00:00–04:59. The trip to work falls in Owl hours; the trip home is in the morning.
- **Evening:** leave 16:00–20:59. The trip to work is in regular service; the trip home falls roughly between midnight and 5 a.m.
- **Night shift** = overnight + evening; **day** = everyone else (including people leaving 21:00–23:59).

Everything is weighted; standard errors use the 80 replicate weights.
""")
code("""
rel = pd.read_csv(config.RAW / "boundaries" / "2020_Census_Tract_to_2020_PUMA.txt", dtype=str, encoding="utf-8-sig")
phl_pumas = rel.loc[(rel.STATEFP == config.STATE_FIPS) & (rel.COUNTYFP == config.COUNTY_FIPS), "PUMA5CE"].unique()

com = p[p.PUMA.isin(phl_pumas) & p.JWDP.notna()].copy()
com["overnight"] = com.JWDP.isin(night_dep)
com["evening"] = com.JWDP.isin(eve_dep)
com["night"] = com.overnight | com.evening
groups = {"night": com.night, "overnight": com.overnight, "evening": com.evening, "day": ~com.night}
pd.DataFrame({"records": {g: m.sum() for g, m in groups.items()},
              "weighted": {g: com.PWGTP[m].sum() for g, m in groups.items()},
              "percent": {g: 100 * pums.weighted_share(com, m) for g, m in groups.items()}}).round(1)
""")
md("""
## 4. A. When commuters leave for work

Weighted commuters by departure time, summed into 30-minute slots. Two reasons not to plot the raw bands: band widths differ (5, 10 or
30 minutes), and self-reported departure times bunch at round clock times (7:00, 7:30, ...), which makes narrow bands spike. Every band
falls inside one 30-minute slot, so the sums are exact. Overnight departures (00:00–04:59) are orange and evening departures
(16:00–20:59) green, the same colors as in the later figures; all other departures are day (gray), including 21:00–23:59: people leaving
then are not counted as night shift, because their trip to work is late but before Owl hours and their trip home is in the morning. The lower panel zooms in on the night-shift slots. Totals for each
window are printed above the figure.
""")
code("""
dep = bands.merge(com.groupby("JWDP").PWGTP.sum().rename("persons"), left_on="code", right_index=True, how="left")
dep["persons"] = dep.persons.fillna(0)
dep["window"] = np.select([dep.code.isin(night_dep), dep.code.isin(eve_dep), dep.start >= 21 * 60],
                          ["overnight", "evening", "late"], "day")
assert np.isclose(dep.persons.sum(), com.PWGTP.sum())
assert ((dep.start // 30) == ((dep.end - 1) // 30)).all(), "a band straddles two 30-minute slots"
windows = dep.groupby("window").persons.sum().reindex(["overnight", "evening", "late", "day"])
print(pd.DataFrame({"persons": windows, "percent": 100 * windows / windows.sum()}).round(1).to_string(), "\\n")

half = (dep.assign(slot=dep.start // 30, group=dep.window.where(dep.window.isin(["overnight", "evening"]), "day"))
        .groupby(["slot", "group"], as_index=False).persons.sum())
style = {"overnight": LABELS["overnight"], "evening": LABELS["evening"], "day": "Day (all other departure times)"}
fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
for ax in axes:
    for gname, lab in style.items():
        d = half[half.group == gname]
        ax.bar(d.slot / 2, d.persons, width=0.5, align="edge", color=COLORS[gname], ec="white", lw=0.5, label=lab)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:,.0f}")
axes[0].set_title("When Philadelphia commuters leave home for work")
axes[0].set_ylabel("Commuters per 30 min")
axes[0].legend(loc="upper right", frameon=False)
axes[1].set_ylim(0, 1.15 * half.loc[half.group != "day", "persons"].max())
axes[1].set_ylabel("Zoom")
axes[1].set_xticks(range(0, 25, 2), [f"{h}:00" for h in range(0, 25, 2)])
axes[1].set_xlim(0, 24)
fig.tight_layout()
""")
md("""
**Figure A2–A3. When each night-shift group leaves.** Share of each group's departures by hour of departure. Overnight departures pile
up just before 5 a.m.; evening departures are spread over the late afternoon.
""")
code("""
hourly = (dep[dep.window.isin(["overnight", "evening"])].assign(hour=lambda d: d.start // 60)
          .groupby(["window", "hour"]).persons.sum())
hourly = hourly / hourly.groupby(level="window").transform("sum")
print((100 * hourly).round(1).to_string())

fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
for ax, w, hours, key in [(axes[0], "overnight", range(0, 5), [4]), (axes[1], "evening", range(16, 21), [16, 17, 18])]:
    s = hourly[w].reindex(hours)
    ax.bar(list(hours), s, color=COLORS[w], width=0.7)
    for h in key:
        ax.text(h, s[h] + 0.01, f"{s[h]:.0%}", ha="center", va="bottom")
    ax.set_xticks(list(hours), [f"{h}:00" for h in hours])
    ax.set_xlabel("Hour of departure (each bar = one hour)")
    ax.set_title(LABELS[w])
axes[0].yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
axes[0].set_ylabel("Share of the group's departures")
fig.tight_layout()
""")
md("""
## 5. B. Profile: overnight, evening and day

The same variables for all four groups, plus each night group's difference from day. Differences get their own replicate-weight standard
errors (the night and day groups come from the same sample). Industries are shown both as the 20 CNS sectors and as 8 groups; the
overnight and evening groups have only 500–700 records each, so the 8 groups are the ones to read for them.
""")
code("""
# Categories of each profile variable; NaN means the record is outside that variable's denominator (e.g. group quarters have no vehicle data)
mode = {"01": "car", "08": "car", "02": "bus", "03": "rail", "04": "rail", "05": "rail", "06": "rail",
        "07": "taxi", "09": "bike", "10": "walk", "12": "other"}
IND8 = {"CNS16": "Health care & social assistance", "CNS08": "Transportation & warehousing",
        "CNS18": "Accommodation & food services", "CNS07": "Retail trade", "CNS05": "Manufacturing",
        "CNS15": "Educational services", "CNS12": "Professional & admin services",
        "CNS13": "Professional & admin services", "CNS14": "Professional & admin services"}
race = np.select([com.HISP != "01", com.RAC1P == "1", com.RAC1P == "2", com.RAC1P == "6"],
                 ["Hispanic", "NH White", "NH Black", "NH Asian"], "NH other")
cats = {
    "vehicles": com.VEH.eq(0).map({True: "none", False: "1+"}).where(com.VEH.notna()),
    "poverty": com.POVPIP.lt(100).map({True: "below", False: "above"}).where(com.POVPIP.notna()),
    "mode": com.JWTRNS.map(mode),
    "industry": com.CNS,
    "industry_group": com.CNS.map(IND8).fillna("Other").where(com.CNS.notna()),
    "sex": com.SEX.map({"1": "male", "2": "female"}),
    "age": pd.cut(com.AGEP, [15, 24, 44, 64, 120], labels=["16-24", "25-44", "45-64", "65+"]),
    "race": pd.Series(race, index=com.index),
}
assert com.JWTRNS.map(mode).notna().all()

rows = []


def add(variable, category, unit, stat):
    \"\"\"stat(d, w, gm) -> statistic for group mask gm. Adds each group's estimate and, except for size, each night group's
    difference from day; all standard errors from the replicate weights.\"\"\"
    base = {"variable": variable, "category": category, "unit": unit}
    for g, gm in groups.items():
        f = lambda d, w: stat(d, w, gm)
        rows.append({**base, "group": g, "est": f(com, "PWGTP"), "se": pums.replicate_se(com, f)})
    if variable != "size":
        for g in ["night", "overnight", "evening"]:
            f = lambda d, w: stat(d, w, groups[g]) - stat(d, w, groups["day"])
            rows.append({**base, "group": f"{g}_minus_day", "est": f(com, "PWGTP"), "se": pums.replicate_se(com, f)})


add("size", "weighted commuters", "persons", lambda d, w, gm: d.loc[gm, w].sum())
add("income", "median household income", "2024 USD", lambda d, w, gm: pums.weighted_median(d, "hh_income", gm, weight=w))
for var, s in cats.items():
    for cat in sorted(s.dropna().unique()):
        add(var, cat, "share", lambda d, w, gm: pums.weighted_share(d, s == cat, gm & s.notna(), weight=w))

order = ["night", "overnight", "evening", "day", "night_minus_day", "overnight_minus_day", "evening_minus_day"]
profile = pd.DataFrame(rows).pivot(index=["variable", "category", "unit"], columns="group", values=["est", "se"])
profile.columns = [g if v == "est" else f"{g}_se" for v, g in profile.columns]
profile = profile[[c for g in order for c in (g, f"{g}_se")]].reset_index()
k = profile.set_index(["variable", "category"])

shown = profile.copy()  # display: share rows as percentages
vals = [c for c in profile if c not in ("variable", "category", "unit")]
shown.loc[shown.unit == "share", vals] *= 100
shown["unit"] = shown.unit.replace({"share": "percent"})
shown.set_index(["variable", "category"]).loc[
    ["size", "income", "vehicles", "poverty", "mode", "industry_group", "age", "race", "sex"],
    ["unit", "night", "overnight", "evening", "day"]].round(1)
""")
md("""
**Figures B2–B16.** Selected profile results as bars. Only the values discussed in the summary are labeled.
""")
code("""
GROUP_ORDER = ["day", "night", "overnight", "evening"]


def group_bars(ax, rows, groups, label_groups, label_rows=None):
    \"\"\"Grouped bars of profile shares (rows = (variable, category) pairs), one bar per group.
    Values are written above the bars of label_groups in label_rows (all rows when None).\"\"\"
    x, width = np.arange(len(rows)), 0.8 / len(groups)
    for i, g in enumerate(groups):
        v = 100 * k.loc[rows, g].to_numpy()
        xs = x + (i - (len(groups) - 1) / 2) * width
        ax.bar(xs, v, width * 0.9, color=COLORS[g], label=LABELS[g])
        for xi, vi, r in zip(xs, v, rows):
            if g in label_groups and (label_rows is None or r in label_rows):
                ax.text(xi, vi + 0.5, f"{vi:.0f}%", ha="center", va="bottom", fontsize=9)
    ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
    ax.set_ylabel("Share of commuters in the group")
    ax.legend(frameon=False, ncol=2, loc="upper right")
""")
code("""
# B2–B3: race and ethnicity
rows = [("race", "NH Black"), ("race", "NH White")]
fig, ax = plt.subplots(figsize=(8, 4.5))
group_bars(ax, rows, GROUP_ORDER, ["day", "night"])
ax.set_xticks(range(len(rows)), ["Non-Hispanic Black", "Non-Hispanic white"])
ax.set_ylim(0, 75)
ax.set_title("Night-shift commuters are more often Black and less often white")
fig.tight_layout()
""")
code("""
# B4–B6: industries over- and under-represented on the night shift
rows = [("industry_group", c) for c in ["Transportation & warehousing", "Accommodation & food services", "Educational services"]]
fig, ax = plt.subplots(figsize=(9, 4.5))
group_bars(ax, rows, GROUP_ORDER, ["day", "night"])
ax.set_xticks(range(len(rows)), ["Transportation & warehousing", "Accommodation & food services", "Educational services"])
ax.set_ylim(0, 25)
ax.set_title("More night-shift commuters work in transportation and food service, fewer in education")
fig.tight_layout()
""")
code("""
# B11: health care is the largest night-shift industry but about as common by day
inds = ["Other"] + sorted([c for c in cats["industry_group"].dropna().unique() if c != "Other"],
                          key=lambda c: k.loc[("industry_group", c), "night"])
rows = [("industry_group", c) for c in inds]
hc = inds.index("Health care & social assistance")
fig, ax = plt.subplots(figsize=(9, 5))
y = np.arange(len(inds))
for g, dy in [("night", 0.2), ("day", -0.2)]:
    v = 100 * k.loc[rows, g].to_numpy()
    ax.barh(y + dy, v, 0.38, color=COLORS[g], label=LABELS[g])
    ax.text(v[hc] + 0.4, y[hc] + dy, f"{v[hc]:.0f}%", va="center", fontsize=9)
ax.set_yticks(y, inds)
ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
ax.set_xlabel("Share of commuters in the group")
ax.set_title("Health care is the largest night-shift industry, but nearly as common by day")
ax.legend(frameon=False, loc="center right")
fig.tight_layout()
""")
code("""
# B15–B16: age runs in opposite directions for overnight and evening commuters
rows = [("age", a) for a in ["16-24", "25-44", "45-64", "65+"]]
fig, ax = plt.subplots(figsize=(9, 4.5))
group_bars(ax, rows, ["day", "overnight", "evening"], ["day", "overnight", "evening"],
           label_rows=[("age", "16-24"), ("age", "45-64")])
ax.set_xticks(range(len(rows)), ["16–24", "25–44", "45–64", "65+"])
ax.set_xlabel("Age")
ax.set_ylim(0, 75)
ax.set_title("Evening commuters are much younger than overnight commuters")
fig.tight_layout()
""")
md("""
## 6. C. How night-shift commuters differ from daytime commuters

Each bar is a night group's share minus the daytime share, in percentage points; one panel per night group. Solid, labelled bars
differ from day by 5 points or more; every such difference is also significant at 90% (checked by the assert below). Pale bars are
smaller differences. For yes/no variables only one side is shown (no vehicle, below poverty, female). Median household income is
printed below.
""")
code("""
VAR_LABEL = {"vehicles": "Vehicles", "poverty": "Poverty", "mode": "Mode", "industry_group": "Industry", "sex": "Sex",
             "age": "Age", "race": "Race"}
items = [(v, c) for v, keep in [("vehicles", ["none"]), ("poverty", ["below"]), ("mode", None), ("industry_group", None),
                                ("age", None), ("race", None), ("sex", ["female"])]
         for c in (keep or sorted(cats[v].dropna().unique()))]
y = np.arange(len(items))[::-1]

fig, axes = plt.subplots(1, 3, figsize=(13, 0.33 * len(items) + 1.5), sharey=True)
for ax, g in zip(axes, ["night", "overnight", "evening"]):
    d = k.loc[items, f"{g}_minus_day"].to_numpy() * 100
    big = np.abs(d) >= 5
    assert (np.abs(d[big]) > 1.645 * 100 * k.loc[items, f"{g}_minus_day_se"].to_numpy()[big]).all()
    ax.barh(y, d, 0.7, color=COLORS[g], alpha=0.25)
    ax.barh(y[big], d[big], 0.7, color=COLORS[g])
    for yi, di in zip(y[big], d[big]):
        ax.text(di + np.sign(di) * 0.4, yi, f"{di:+.0f}", va="center", ha="left" if di > 0 else "right", fontsize=8)
    for i in np.flatnonzero([a[0] != b[0] for a, b in zip(items[:-1], items[1:])]):
        ax.axhline(y[i] - 0.5, color="0.85", lw=0.8)
    ax.axvline(0, color="0.3", lw=0.8)
    ax.set_xlim(-17, 17)
    ax.set_title(LABELS[g])
    ax.set_xlabel("vs day (percentage points)")
axes[0].set_yticks(y, [f"{VAR_LABEL[v]} · {c}" for v, c in items])
axes[0].set_ylim(-0.6, len(items) - 0.4)
fig.suptitle("How night-shift commuters differ from daytime commuters  ·  solid = 5 points or more")
fig.tight_layout()

inc = k.loc[("income", "median household income")]
for g in ["night", "overnight", "evening", "day"]:
    print(f"Median household income, {LABELS[g]}: ${inc[g]:,.0f} (90% CI ± ${1.645 * inc[g + '_se']:,.0f})")
""")
md("""
## 7. Citywide parameters (used in step 2)

- `p_evening`: among people departing after 4 p.m., the share departing 16:00–21:00; converts B08302_015 into evening-shift commuters.
- Night bus share: share of night-shift commuters who take the bus (`JWTRNS = 02`).
- Car-free multiplier = car-free rate of night-shift commuters ÷ car-free rate of all commuters; reported in the text only, not mapped.
""")
code("""
def est(df, f):
    return {"est": f(df, "PWGTP"), "se": pums.replicate_se(df, f)}

late, carfree, has_veh = com.JWDP.isin(pm_dep), com.VEH.eq(0), com.VEH.notna()
params = {
    "night_share": est(com, lambda d, w: pums.weighted_share(d, d.night, weight=w)),
    "p_evening": est(com, lambda d, w: pums.weighted_share(d, d.evening, late, weight=w)),
    "night_bus_share": est(com, lambda d, w: pums.weighted_share(d, d.JWTRNS == "02", d.night, weight=w)),
    "carfree_night": est(com, lambda d, w: pums.weighted_share(d, carfree, d.night & has_veh, weight=w)),
    "carfree_all": est(com, lambda d, w: pums.weighted_share(d, carfree, has_veh, weight=w)),
    "carfree_multiplier": est(com, lambda d, w: pums.weighted_share(d, carfree, d.night & has_veh, weight=w)
                                                / pums.weighted_share(d, carfree, has_veh, weight=w)),
}
shown = pd.DataFrame(params).T
is_share = shown.index != "carfree_multiplier"
shown.loc[is_share] *= 100
shown.assign(unit=np.where(is_share, "percent", "ratio")).round(2)
""")
md("""
## 8. F. How car-free commuters get to work

Only commuters whose household has no vehicle: the share using each mode, night shift vs day. The car-free rate alone does not say who
depends on transit; this shows what car-free night-shift commuters actually rely on. "Car" here means riding with someone else or a
borrowed vehicle. ACS has no separate ride-hailing option, so ride-hailing is mostly reported as taxi or "other".
Overnight and evening are combined (195 records) to keep the intervals usable.
""")
code("""
m = cats["mode"]
rows = []
for cat in sorted(m.unique()):
    stat = lambda d, w, gm: pums.weighted_share(d, m == cat, gm & carfree, weight=w)
    row = {"mode": cat, "records_night": (carfree & com.night & (m == cat)).sum(),
           "records_day": (carfree & ~com.night & (m == cat)).sum()}
    for g in ["night", "day"]:
        row[g], row[f"{g}_se"] = est(com, lambda d, w: stat(d, w, groups[g])).values()
    row["diff"], row["diff_se"] = est(com, lambda d, w: stat(d, w, groups["night"]) - stat(d, w, groups["day"])).values()
    rows.append(row)
carfree_mode = pd.DataFrame(rows).sort_values("night", ascending=False, ignore_index=True)
print(f"Car-free commuter records: night {(carfree & com.night).sum()}, day {(carfree & ~com.night).sum()}")
as_pct(carfree_mode, ["night", "night_se", "day", "day_se", "diff", "diff_se"]).round(1)
""")
md("""
The figure folds taxi, bike and other into "Other"; their separate shares are in the table above. Bus, the main mode, is the only
coloured segment.
""")
code("""
MODE_LABEL = {"bus": "Bus", "rail": "Rail", "walk": "Walk", "car": "Car (riding with others / borrowed)",
              "taxi": "Taxi", "bike": "Bike", "other": "Other"}
cf = carfree_mode.set_index("mode")
PARTS = {"Bus": ["bus"], "Car (ride / borrowed)": ["car"], "Walk": ["walk"], "Rail": ["rail"],
         "Other (taxi, bike, other)": ["taxi", "bike", "other"]}
SEG = ["#6250d6", "#6f6e69", "#93928c", "#b6b5af", "#d6d5d0"]  # bus accent, then a gray ramp; names inside carry identity
fig, ax = plt.subplots(figsize=(10, 2.8))
for yi, g in [(1, "night"), (0, "day")]:
    left = 0
    for (name, modes), c in zip(PARTS.items(), SEG):
        w = cf.loc[modes, g].sum()
        ax.barh(yi, w, 0.6, left=left, color=c, ec="white", lw=1.5, label=name if g == "night" else None)
        if w > 0.06:
            ax.text(left + w / 2, yi, f"{name.split(' (')[0]}\\n{w:.0%}", ha="center", va="center", fontsize=9.5,
                    fontweight="bold", color="0.1" if c in SEG[3:] else "white")
        left += w
ax.set_yticks([1, 0], ["Night shift", "Day"])
ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
ax.set_xlim(0, 1)
ax.grid(False)
ax.legend(ncol=5, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=9)
ax.set_title("How commuters without a household vehicle get to work", pad=30)
fig.tight_layout()
""")
md("""
## 9. E. Commute time

`JWMNP` is the usual one-way travel time to work in minutes (self-reported, often rounded to 5 or 10 minutes). It covers only the **trip
to work**, so the groups play different roles:

- **Overnight** commuters travel to work in Owl hours, so their bus times reflect night service.
- **Evening** commuters travel to work in regular service; their night trip home is not observed. They act as a check: if the gap shows
  up for them too, it is not about night service.

Because travel times also depend on how far people go, the comparison is the **bus − car gap**: at night roads are empty, so car trips
should get shorter. If the bus − car gap is wider for overnight commuters than for day commuters, the extra time points to night bus
service. Means are used (rounding makes medians jump between round numbers). Overnight bus riders are only about 50 records, so
intervals are wide.
""")
code("""
mean_time = lambda d, w, g, md_: pums.weighted_mean(d, "JWMNP", groups[g] & (m == md_), weight=w)
gap = lambda d, w, g: mean_time(d, w, g, "bus") - mean_time(d, w, g, "car")
rows = []
for md_ in ["bus", "rail", "car", "walk"]:
    for g in ["overnight", "evening", "day"]:
        rows.append({"measure": md_, "group": g, "records": (groups[g] & (m == md_)).sum(),
                     **dict(zip(["minutes", "se"], est(com, lambda d, w: mean_time(d, w, g, md_)).values()))})
for g in ["overnight", "evening", "day"]:
    rows.append({"measure": "bus_minus_car", "group": g, "records": np.nan,
                 **dict(zip(["minutes", "se"], est(com, lambda d, w: gap(d, w, g)).values()))})
for g in ["overnight", "evening"]:
    rows.append({"measure": "bus_minus_car_vs_day", "group": g, "records": np.nan,
                 **dict(zip(["minutes", "se"], est(com, lambda d, w: gap(d, w, g) - gap(d, w, "day")).values()))})
commute_time = pd.DataFrame(rows)
commute_time.round(1)
""")
md("""
**Figure E. Overnight bus trips to work take much longer.** Each bar is the mean bus trip to work for the group, split into the mean car
trip (dark gray, as in figure F) and the extra time the bus takes (group colour). The extra time is the bus − car gap; evening is the check group.
""")
code("""
t = commute_time.set_index(["measure", "group"])
ge = ["overnight", "evening", "day"]
yy = np.arange(3)[::-1]
fig, ax = plt.subplots(figsize=(8, 3.4))
for yi, g in zip(yy, ge):
    car, extra = t.loc[("car", g), "minutes"], t.loc[("bus_minus_car", g), "minutes"]
    ax.barh(yi, car, 0.6, color="#6f6e69")  # car: same dark gray as figure F
    ax.barh(yi, extra, 0.6, left=car, color=COLORS[g])
    ax.text(car / 2, yi, f"{car:.0f}", ha="center", va="center", fontsize=9, color="white")
    ax.text(car + extra / 2, yi, f"+{extra:.0f}", ha="center", va="center", fontsize=9, fontweight="bold",
            color="0.1" if g == "day" else "white")
    ax.text(car + extra + 0.8, yi, f"{car + extra:.0f} min", va="center", fontsize=9)
car0, extra0 = t.loc[("car", ge[0]), "minutes"], t.loc[("bus_minus_car", ge[0]), "minutes"]
ax.text(car0 / 2, yy[0] + 0.45, "Car", ha="center", va="bottom", fontsize=10, color="0.3")
ax.text(car0 + extra0 / 2, yy[0] + 0.45, "Bus addition", ha="center", va="bottom", fontsize=10, color="0.3")
ax.text(car0 + extra0 + 0.8, yy[0] + 0.45, "Bus total", ha="left", va="bottom", fontsize=10, color="0.3")
ax.set_yticks(yy, ["Overnight", "Evening (check)", "Day"])
ax.set_ylim(-0.5, 2.8)
ax.set_xlim(0, 75)
ax.set_xticks([])
ax.grid(False)
ax.spines["bottom"].set_visible(False)
ax.set_title("Bus trips to work take longer than car trips, most of all overnight (minutes)")
fig.tight_layout()
""")
md("""
## 10. Work-end industry night shares p̃ₖ

Scope: all workers employed in Philadelphia (`POWSP = 042`, `POWPUMA = 03200`) with an industry, including those working from home.
Night = arrival 00:00–04:59 (overnight shift) or departure 16:00–21:00 (evening shift). pₖ is shrunk toward the citywide share so
that industries with small samples do not swing too far: p̃ₖ = (nₖ·pₖ + m·p_all) ÷ (nₖ + m), m = 30.
Also computed: each industry's share of all night-shift workers, which depends on industry size as well as the rate.
""")
code("""
wk = p[(p.POWSP == "042") & (p.POWPUMA == config.PHL_POWPUMA) & p.CNS.notna()].copy()
wk["overnight"] = wk.JWAP.isin(night_arr)
wk["evening"] = wk.JWDP.isin(eve_dep)
assert not (wk.overnight & wk.evening).any(), "overnight and evening shifts overlap"
wk["night"] = wk.overnight | wk.evening
params["p_all_work"] = est(wk, lambda d, w: pums.weighted_share(d, d.night, weight=w))
p_all = params["p_all_work"]["est"]

share = pd.DataFrame({"CNS": config.WORK_SECTORS, "name": [pums.CNS_NAMES[c] for c in config.WORK_SECTORS]})
share["n"] = share.CNS.map(wk.CNS.value_counts()).fillna(0).astype(int)
share[["p", "se"]] = [list(est(wk, lambda d, w: pums.weighted_share(d, d.night, d.CNS == k, weight=w)).values())
                      if n else [np.nan, np.nan] for k, n in zip(share.CNS, share.n)]
share["p_tilde"] = (share.n * share.p.fillna(0) + config.SHRINK_M * p_all) / (share.n + config.SHRINK_M)
share[["share_of_night_workers", "share_of_night_workers_se"]] = [
    list(est(wk, lambda d, w: pums.weighted_share(d, d.CNS == k, d.night, weight=w)).values()) for k in share.CNS]

# Acceptance: all 20 industries have a value; p̃ in 0–1; transportation/warehousing and accommodation/food above the citywide share
assert len(share) == 20 and share.p_tilde.between(0, 1).all()
assert (share.set_index("CNS").loc[["CNS08", "CNS18"], "p_tilde"] > p_all).all()
print(f"Working in Philadelphia: {len(wk):,} records, {wk.PWGTP.sum():,.0f} weighted; all-industry night share p_all = {p_all:.1%}")
as_pct(share, ["p", "se", "p_tilde", "share_of_night_workers", "share_of_night_workers_se"]).round(1)
""")
md("""
Night shares for the three LODES origin–destination industry groups (SI01 goods producing; SI02 trade, transportation and
utilities; SI03 all other services). Step 04b uses them to turn OD job counts into night-shift flows. The groups are large, so no
shrinkage is needed.
""")
code("""
wk["SI"] = wk.CNS.map(pums.CNS_SI)
si = pd.DataFrame([{"SI": k, "n": (wk.SI == k).sum(),
                    **dict(zip(["p", "se"], est(wk, lambda d, w: pums.weighted_share(d, d.night, d.SI == k, weight=w)).values()))}
                   for k in ["SI01", "SI02", "SI03"]])
assert si.n.sum() == len(wk)
as_pct(si, ["p", "se"]).round(1)
""")
md("""
## 11. D. Industry night shares

Left: bars are the shrunk share p̃ₖ that step 2 multiplies by LODES jobs, sorted. Black ticks are the ATUS 2024–2025 national share
used in the step 6c sensitivity version (ATUS counts anyone who usually works evening, night or rotating shifts, a wider definition,
so its level is higher; compare the ordering, not the level). ATUS is published only by BLS supersector, so industries in the same
supersector share one value (e.g. arts and entertainment inherits leisure and hospitality's 40%). The dashed line is the all-industry
share. Industries with fewer than 100 records are left out of the figure (their raw share pₖ is unreliable); their values, and
every industry's record count n, are in the table above. Step 2 still uses all 20 industries.

Right: each industry's share of all night-shift workers; industries with 5% or more are solid and labelled. A high rate is not the same as many workers: health care has a moderate rate but
the most night-shift workers because it is the largest industry.
""")
code("""
atus = pd.read_csv(config.RAW / "atus" / "atus_night_share.csv").set_index("CNS")
s = share.set_index("CNS").join(atus.share_2024_2025.where(atus.flag.isna()).rename("atus")).sort_values("p_tilde")
s = s[s.n >= 100]  # small samples are left out of the figure only
yy = np.arange(len(s))
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 6.5), sharey=True, gridspec_kw={"width_ratios": [2.2, 1]})
ax1.barh(yy, s.p_tilde, 0.65, color=COLORS["night"], label="PUMS shrunk share p̃ₖ (used in step 2)")
ax1.scatter(s.atus, yy, marker="|", color="0.1", s=160, linewidths=2, zorder=3, label="ATUS 2024–25 national share")
ax1.axvline(p_all, color=COLORS["night"], ls="--", lw=0.8, label=f"All industries (PUMS, {p_all:.1%})")
ax1.set_xlim(0, 0.45)
ax1.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
ax1.set_yticks(yy, s["name"])
ax1.set_xlabel("Share of the industry's workers on night shifts")
ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2, frameon=False)
ax1.set_title("Night-shift share by industry (work end)")
hi = s.share_of_night_workers >= 0.05  # highlight industries holding 5% or more of night-shift workers
ax2.barh(yy, s.share_of_night_workers, color=COLORS["night"], height=0.6, alpha=0.25)
ax2.barh(yy[hi], s.share_of_night_workers[hi], color=COLORS["night"], height=0.6)
for yi, v in zip(yy[hi], s.share_of_night_workers[hi]):
    ax2.text(v + 0.005, yi, f"{v:.0%}", va="center", fontsize=9)
ax2.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
ax2.set_xlabel("Share of all night-shift workers")
ax2.set_title("Where night-shift workers are")
fig.tight_layout()
""")
md("""
## 12. Night-shift commuters per PUMA

Night-shift commuters summed by home PUMA, for the consistency check against the step 2 ACS allocation
(ACS definition: B08302_002 + B08302_015 × `p_evening`).
""")
code("""
rows = []
for puma, d in com.groupby("PUMA"):
    row = {"puma": puma, "records": len(d)}
    for col in ["overnight", "evening", "night"]:
        f = lambda x, w: x.loc[x[col], w].sum()
        row[col], row[f"{col}_se"] = f(d, "PWGTP"), pums.replicate_se(d, f)
    rows.append(row)
puma_night = pd.DataFrame(rows)
puma_night.round(0)
""")
md("## 13. Save")
code("""
profile.to_csv(OUT["01_profile"]["profile"], index=False)
share.to_csv(OUT["01_profile"]["industry_share"], index=False)
puma_night.to_csv(OUT["01_profile"]["puma_night"], index=False)
json.dump(params, open(OUT["01_profile"]["params"], "w"), indent=2)
dep.to_csv(OUT["01_profile"]["departure_time"], index=False)
carfree_mode.to_csv(OUT["01_profile"]["carfree_mode"], index=False)
commute_time.to_csv(OUT["01_profile"]["commute_time"], index=False)
si.to_csv(OUT["01_profile"]["si_night_share"], index=False)
for f in OUT["01_profile"].values():
    print(f.name, f"{f.stat().st_size / 1e3:.0f} KB")
""")
md("""
## 14. Summary

**Size and timing (section 4).** About 54,000 Philadelphia residents, 9.0% of those who travel to work, work night shifts. 23,700
(4.0%) leave home between midnight and 4:59 a.m. (overnight) and 30,500 (5.1%) leave between 4:00 and 8:59 p.m. (evening), so their
trip home falls after midnight. Half of overnight commuters leave between 4:00 and 4:59 a.m.; evening departures are spread over the
late afternoon, with about four in five leaving between 4:00 and 6:59 p.m.

**Who they are (section 5).** Both groups differ from daytime commuters in the same ways. Their median household income is about
\\$10,600 lower (\\$84,300 vs. \\$95,000). They are more often non-Hispanic Black (46% vs. 36%) and less often non-Hispanic white (28%
vs. 37%). They are roughly twice as likely to work in transportation and warehousing (12% vs. 6%) and in accommodation and food services
(12% vs. 7%), and half as likely to work in education (6% vs. 12%) or professional and technical services (3% vs. 7%); public
administration, other services and real estate are also less common. Fewer commute by rail (5% vs. 8%). Health care is their largest
industry (24%), but it is nearly as common among day commuters (22%). Night-shift and day commuters do not differ in retail employment,
in the share who are Hispanic or aged 25 to 44, in taxi use, or in the overall share without a vehicle (18% vs. 17%).

**Overnight vs. evening (section 5).** Combining the two groups hides differences that run in opposite directions. Evening commuters
are more likely than overnight commuters to live without a vehicle (22% vs. 14%) and to ride the bus (17% vs. 10%), and are more often
women (56% vs. 41%). They are also much younger: a quarter are 16 to 24, twice the daytime share and almost three times the overnight
share (9%), and only 27% are 45 or older, against 36% of day and 39% of overnight commuters. Overnight commuters rely on cars the most
(73% vs. 66% of day commuters).

**Commuters without a vehicle (section 8).** For car-free night-shift commuters the bus is the main way to work (43%, vs. 38% by day).
They walk (13% vs. 20%), take rail (8% vs. 14%) and bike (2% vs. 4%) less than car-free day commuters.

**Commute time (section 9).** Overnight commuters who take the bus spend 62 minutes getting to work, 19 minutes more than daytime bus
riders. Overnight drivers spend 35 minutes, only 4 minutes more than daytime drivers, which suggests that longer distances explain only
part of the bus gap.

**Industries at the workplace (section 11).** Among everyone who works in Philadelphia, night-shift rates are highest in accommodation
and food services and in transportation and warehousing (both 12%), followed by wholesale trade (9%), administrative and support
services (8%), health care (7%) and retail (7%), against 6% across all industries; professional and technical services, utilities,
real estate, education and public administration are all below 4%. Because it is so large, health care still employs the most
night-shift workers (28%), ahead of accommodation and food services (12%), transportation and warehousing (12%) and retail (9%).
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
