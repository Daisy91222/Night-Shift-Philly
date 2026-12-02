"""Generate notebooks/02_place_on_network.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb02.py <notebook path>"""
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

# Step 2: placing commuters on the network

**Purpose:** Step 1 shows who night-shift commuters are, but not where they are. To measure their access to night stops, they must
be placed where they live and where they work, on the walk network.

**Method:** At the home end, ACS tract counts of night departures (overnight departures, plus late departures × the evening share
from step 1) are split to census blocks by population and then to the walk-network nodes within 15 m of each block. At the work end,
LODES jobs per block are weighted by each industry's night share from step 1 and placed on nodes the same way; three alternative
weightings are kept for comparison. A PUMA-level check compares the home-end totals with the PUMS estimates.
""")
code("""
import json
import sys
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import config
from config import OUT
from src import network
""")
md("""
## 1. Read data

ACS columns are renamed to the readable names in `config.ACS_VARS`; MOE columns get a `_moe` suffix; GEOIDs are always strings.
""")
code("""
# ACS tract table + TIGER tract boundaries (ALAND is used for density)
raw = json.load(open(config.RAW / "acs" / f"acs5_{config.ACS_YEAR}_tracts.json"))
acs = pd.DataFrame(raw[1:], columns=raw[0])
acs["tract_geoid"] = acs.state + acs.county + acs.tract
names = {**config.ACS_VARS, **{k[:-1] + "M": v + "_moe" for k, v in config.ACS_VARS.items()}}
acs = acs.rename(columns=names)[["tract_geoid", *names.values()]]
acs[list(names.values())] = acs[list(names.values())].apply(pd.to_numeric)
assert (acs.drop(columns="tract_geoid") >= 0).all().all(), "ACS contains negative sentinel values"

tracts = gpd.read_file(config.RAW / "boundaries" / f"tl_2024_{config.STATE_FIPS}_tract.zip")
tracts = (tracts.loc[tracts.COUNTYFP == config.COUNTY_FIPS, ["GEOID", "ALAND", "geometry"]]
          .rename(columns={"GEOID": "tract_geoid"}).to_crs(config.CRS).merge(acs, on="tract_geoid"))
assert len(tracts) == len(acs)
print(f"{len(tracts)} tracts")
""")
code("""
# 2020 block population and boundaries; LODES WAC limited to Philadelphia blocks; step 0 nodes; step 1 parameters
blocks = gpd.read_file(config.RAW / "census_blocks" / "blocks2020_phl.geojson", columns=["GEOID", "POP100"])
blocks = (blocks.rename(columns={"GEOID": "block_geoid", "POP100": "pop"}).to_crs(config.CRS)
          .assign(tract_geoid=lambda d: d.block_geoid.str[:11]))

wac = pd.read_csv(config.RAW / "lodes" / f"pa_wac_S000_JT00_{config.LODES_YEAR}.csv.gz", dtype={"w_geocode": str})
wac = (wac[wac.w_geocode.str.startswith(config.STATE_FIPS + config.COUNTY_FIPS)]
       .rename(columns={"w_geocode": "block_geoid"}).set_index("block_geoid"))
assert wac.index.isin(blocks.block_geoid).all(), "some LODES blocks are missing from the 2020 block boundaries"

nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
params = json.load(open(OUT["01_profile"]["params"]))
p_evening = params["p_evening"]["est"]
share = pd.read_csv(OUT["01_profile"]["industry_share"]).set_index("CNS")
print(f"{len(blocks):,} blocks (population {blocks['pop'].sum():,}), {len(wac):,} LODES blocks ({wac.C000.sum():,} jobs), "
      f"{len(nodes):,} nodes; p_evening = {p_evening:.1%}")
""")
md("""
## 2. Home-end commuters (tracts)

Overnight = B08302_002 (departure 0:00–4:59); evening = B08302_015 (departure 4:00–11:59 p.m.) × `p_evening`.
`p_evening` is a single citywide share while the actual share differs by PUMA; the consistency check in section 8 shows by how much.
""")
code("""
tracts["overnight"] = tracts.depart_0000_0459
tracts["evening"] = tracts.depart_1600_2359 * p_evening
tracts["night"] = tracts.overnight + tracts.evening
print(tracts[["overnight", "evening", "night"]].sum().round().to_string())
print(f"Share of commuters with a departure time: {tracts.night.sum() / tracts.workers_total.sum():.1%} "
      f"(step 1 PUMS: {params['night_share']['est']:.1%})")
""")
md("""
## 3. Block → node lookup table

Buffer each block by 15 m and split evenly among the nodes inside; blocks with no node even after buffering fall back to
"centroid → nearest node". Shared by the home end and the work end.
""")
code("""
lookup = network.block_node_lookup(blocks, nodes)
per_block = lookup.drop_duplicates("block_geoid")
assert len(per_block) == len(blocks) and np.allclose(lookup.groupby("block_geoid").share.sum(), 1)
print(f"Lookup table: {len(lookup):,} rows; median nodes per block {lookup.groupby('block_geoid').size().median():.0f}; "
      f"blocks falling back to the nearest node: {per_block.fallback.sum():,} ({per_block.fallback.mean():.1%})")
""")
md("""
## 4. Home end: tract → block → node

Split to blocks by 2020 population, then to nodes via the lookup table.
""")
code("""
home_cols = ["overnight", "evening", "night"]
home_blocks = network.tract_to_blocks(tracts, blocks, home_cols)
home_nodes = (network.blocks_to_nodes(home_blocks, lookup, home_cols)
              .rename(columns={"overnight": "w_overnight", "evening": "w_evening", "night": "w_total"}))
print(f"{len(home_nodes):,} nodes, {(home_nodes.w_total > 0).sum():,} with positive weight")
""")
md("""
## 5. Work end: LODES block → node

LODES is already at block level, so the tract step is skipped. Block value = Σₖ CNSk jobs × shareₖ, in four versions (`config.WORK_VERSIONS`):

| Version | shareₖ |
| --- | --- |
| pums (main result) | p̃ₖ from step 1, all 20 industries |
| atus | ATUS 2024–2025 national night shares |
| three_sector | 1 for CNS08, 16, 18 and nothing else (original plan; measured in jobs, not night-shift workers) |
| pums_no_cns16 | p̃ₖ without healthcare CNS16 |

The four versions have different totals, so only their rankings, not absolute numbers, should be compared; the main results use
pums, and step 6 tables list the other three for reference.
""")
code("""
atus = pd.read_csv(config.RAW / "atus" / "atus_night_share.csv").set_index("CNS")
versions = {
    "pums": share.p_tilde[config.WORK_SECTORS],
    "atus": atus.share_2024_2025[config.WORK_SECTORS],
    "three_sector": pd.Series(1.0, index=["CNS08", "CNS16", "CNS18"]),
    "pums_no_cns16": share.p_tilde[config.WORK_SECTORS].drop("CNS16"),
}
assert set(versions) == set(config.WORK_VERSIONS)
work_cols = [f"w_{k}" for k in versions]
work_blocks = pd.DataFrame({f"w_{k}": network.work_weights(wac, s) for k, s in versions.items()}).reset_index()
work_nodes = network.blocks_to_nodes(work_blocks, lookup, work_cols)

summary = pd.DataFrame({"total": work_blocks[work_cols].sum(),
                        "percent_of_jobs": 100 * work_blocks[work_cols].sum() / wac.C000.sum()})
print(summary.round(1).to_string())
print(f"\\nCheck: the pums percent of jobs should be close to the step 1 all-industry work-end night share "
      f"{params['p_all_work']['est']:.1%} (the gap comes from different industry mixes in LODES and PUMS)")
""")
md("""
## 6. Where night-shift commuters live and work

An overview at tract level: home-end night-shift commuters (section 2) and work-end night-shift workers (section 5, pums version),
both per square mile of land. The two maps share one set of class breaks, each class double the one before (100, 200, 400, 800;
close to the quintiles of all home and work tract values together), so the same colour means the same density on both. These are static reference maps; interactive maps come later with the website.
""")
code("""
from matplotlib.patches import Patch

SQMI = 2_589_988  # square metres per square mile
work_tract = work_blocks.groupby(work_blocks.block_geoid.str[:11]).w_pums.sum()
dens = pd.DataFrame({"home": tracts.night.to_numpy(),
                     "work": tracts.tract_geoid.map(work_tract).fillna(0).to_numpy()}, index=tracts.index)
dens = dens.div(tracts.ALAND / SQMI, axis=0)
breaks = [100, 200, 400, 800]
RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]  # one blue (step 1 "all night shift"), light to dark
edges = [0, *breaks, np.inf]
labels = [f"{a:,.0f}–{b:,.0f}" if np.isfinite(b) else f"{a:,.0f} or more" for a, b in zip(edges[:-1], edges[1:])]

fig, axes = plt.subplots(1, 2, figsize=(14, 8))
for ax, col, title in [(axes[0], "home", f"Where they live ({tracts.night.sum():,.0f} night-shift commuters)"),
                       (axes[1], "work", f"Where they work ({work_blocks.w_pums.sum():,.0f} night-shift workers)")]:
    tracts.plot(ax=ax, color=[RAMP[i] for i in np.digitize(dens[col], breaks)], edgecolor="white", linewidth=0.3)
    ax.set_axis_off()
    ax.set_title(title)
axes[1].legend(handles=[Patch(color=c, label=l) for c, l in zip(RAMP, labels)], title="Per square mile",
               loc="lower right", frameon=False, fontsize=9)
fig.tight_layout()
top = dens.rank(ascending=False) <= 20
print(f"Top 20 tracts by density hold {tracts.night[top.home].sum() / tracts.night.sum():.0%} of home-end commuters and "
      f"{dens.work[top.work].mul(tracts.ALAND / SQMI)[top.work].sum() / work_blocks.w_pums.sum():.0%} of work-end workers")
""")
md("""
## 7. Bivariate map data

At tract level: night-shift departure density (persons per square mile of land) × car-free commuter share (B08141_002 / B08141_001),
each in tertiles. The two come from different tables and cannot be cross-tabulated, so the map shows the two conditions **overlapping**
in the same tract, not "car-free night-shift commuters". Tracts with no commuters are not classified.
""")
code("""
tracts["night_density"] = tracts.night / (tracts.ALAND / 2_589_988)  # ALAND is in square metres
tracts["carfree_share"] = tracts.commuters_no_vehicle / tracts.commuters_total
ok = tracts.commuters_total > 0
cls = tracts.loc[ok, ["night_density", "carfree_share"]].apply(lambda s: pd.qcut(s, 3, labels=False) + 1)
tracts["night_class"] = cls.night_density.astype("Int64")
tracts["carfree_class"] = cls.carfree_share.astype("Int64")
tracts["bivar_class"] = cls.night_density.astype(str) + "-" + cls.carfree_share.astype(str)
print(f"Unclassified tracts: {(~ok).sum()}")
pd.crosstab(tracts.carfree_class, tracts.night_class, margins=True)
""")
md("""
The map highlights where the two conditions overlap. Dark blue: tracts in the top third on both night-shift departure density and
car-free share. Light blue: top third on one and middle third on the other. The blue is the "all night shift" colour from step 1;
one hue in three lightness steps stays readable for colour-blind readers. All nine classes are kept in `bivar_class` in the saved file.
""")
code("""
from matplotlib.patches import Patch

LEVEL = {"3-3": "both", "3-2": "one", "2-3": "one"}
FILL = {"both": "#2a78d6", "one": "#a9c9ef", "rest": "#e9e8e4"}
na = tracts.bivar_class.isna()
fig, ax = plt.subplots(figsize=(8, 9))
tracts[~na].plot(ax=ax, color=tracts.bivar_class[~na].map(LEVEL).fillna("rest").map(FILL).tolist(),
                 edgecolor="white", linewidth=0.3)
tracts[na].plot(ax=ax, facecolor="white", edgecolor="0.75", hatch="////", linewidth=0.2)
ax.set_axis_off()
ax.set_title("Where night-shift departures and car-free commuters overlap (tract tertiles)")
ax.legend(handles=[Patch(color=FILL["both"], label="Top third on both"),
                   Patch(color=FILL["one"], label="Top third on one, middle third on the other"),
                   Patch(color=FILL["rest"], label="Other tracts"),
                   Patch(facecolor="white", edgecolor="0.6", hatch="////", label="No commuters")],
          loc="lower right", frameon=False, fontsize=9);
""")
md("""
## 8. Consistency check

Sum ACS overnight and evening commuters to PUMAs and compare with the step 1 PUMS estimate for each PUMA. ACS standard error = MOE ÷ 1.645,
summed as the root of the sum of squares; the ACS evening standard error covers only the B08302_015 error, not the error in `p_evening`.
z = (ACS − PUMS) ÷ root of the sum of squared standard errors.
Both come from the same ACS 5-year sample, so overnight should match almost exactly; evening differences mainly reflect the gap between
the single citywide `p_evening` and each PUMA's actual share.
""")
code("""
tp = pd.read_csv(OUT["00_network"]["tract_puma"], dtype=str)
t = tracts.merge(tp, on="tract_geoid").assign(
    overnight_se=lambda d: d.depart_0000_0459_moe / 1.645,
    evening_se=lambda d: p_evening * d.depart_1600_2359_moe / 1.645,
    night_se=lambda d: np.hypot(d.overnight_se, d.evening_se))
se = ["overnight_se", "evening_se", "night_se"]


def by_puma(df):
    \"\"\"Sum by PUMA and add a citywide row; standard errors as root of the sum of squares (units assumed independent).\"\"\"
    d = df.assign(**{c: df[c] ** 2 for c in se}).groupby("puma")[home_cols + se].sum()
    d.loc["City"] = d.sum()
    d[se] = np.sqrt(d[se])
    return d


acs_p = by_puma(t)
pums_p = by_puma(pd.read_csv(OUT["01_profile"]["puma_night"], dtype={"puma": str}))
assert set(acs_p.index) == set(pums_p.index), "PUMA codes do not match"
check = acs_p.add_prefix("acs_").join(pums_p.add_prefix("pums_"))
for c in home_cols:
    check[f"{c}_ratio"] = check[f"acs_{c}"] / check[f"pums_{c}"]
    check[f"{c}_z"] = (check[f"acs_{c}"] - check[f"pums_{c}"]) / np.hypot(check[f"acs_{c}_se"], check[f"pums_{c}_se"])
check = check.rename_axis("puma").reset_index()
counts = [f"{p}_{c}" for c in home_cols for p in ("acs", "pums")]
check[["puma"] + counts + [f"{c}_z" for c in home_cols]].round({c: 0 for c in counts} | {f"{c}_z": 1 for c in home_cols}).astype(
    {c: int for c in counts})
""")
md("""
**Result.** ACS and PUMS agree. Every PUMA has |z| below 1.5 for overnight, evening and all night-shift commuters (largest: 1.3, 1.4
and 1.1), and the citywide totals differ by less than 1% (53,877 from ACS vs. 54,239 from PUMS, z = −0.1). The single citywide
`p_evening` therefore does not distort the PUMA totals by more than sampling error.
""")
md("""
## 9. Checks and save

Acceptance: node weights sum to the input totals (error < 0.1%); no NaN; record the weight carried by fallback blocks.
""")
code("""
assert np.allclose(home_nodes[["w_overnight", "w_evening", "w_total"]].sum(), tracts[home_cols].sum(), rtol=1e-3)
assert np.allclose(work_nodes[work_cols].sum(), work_blocks[work_cols].sum(), rtol=1e-3)
assert not home_nodes.isna().any().any() and not work_nodes.isna().any().any()

fb = per_block.block_geoid[per_block.fallback]
print(f"Fallback blocks carry {home_blocks.night[home_blocks.block_geoid.isin(fb)].sum() / home_blocks.night.sum():.2%} "
      f"of the home-end weight and "
      f"{work_blocks.w_pums[work_blocks.block_geoid.isin(fb)].sum() / work_blocks.w_pums.sum():.2%} of the work-end weight")

home_nodes.to_parquet(OUT["02_place"]["home_nodes"])
work_nodes.to_parquet(OUT["02_place"]["work_nodes"])
tracts.to_parquet(OUT["02_place"]["tract_bivariate"])
check.to_csv(OUT["02_place"]["consistency"], index=False)
lookup.to_parquet(OUT["02_place"]["block_nodes"])
work_blocks.to_parquet(OUT["02_place"]["work_blocks"])
for f in OUT["02_place"].values():
    print(f.name, f"{f.stat().st_size / 1e6:.1f} MB")
""")

md("""
## 10. Summary

**Home end (sections 2 and 4).** About 53,900 night-shift commuters live in Philadelphia's 408 tracts: 24,000 leave home between
midnight and 4:59 a.m. (overnight) and 29,900 are evening commuters (ACS 4:00–11:59 p.m. departures × `p_evening` = 66.0%). That is
9.1% of commuters with a departure time, close to the 9.0% from PUMS in step 1. They are split to 2020 blocks by population and then to
walk-network nodes; 114,143 nodes carry home-end weight.

**Placing blocks on nodes (section 3).** Each block is split evenly among the nodes within 15 m of it (median 12 nodes per block).
Only 1.9% of blocks have no node nearby and fall back to the nearest node, and they carry 0.03% of the weight. Node totals match the
input totals.

**Work end (section 5).** Weighting LODES jobs by the step 1 industry night shares p̃ₖ gives about 47,400 night-shift workers at
Philadelphia workplaces, 6.2% of 762,500 jobs (PUMS: 6.0%). The three other versions have different totals (ATUS 14.5%, the three-sector
jobs count 39.4%, p̃ₖ without health care 4.2%), so only their rankings, not their totals, should be compared;
the main results use the PUMS version, and step 6 tables list the others for reference.

**Where they live and work (section 6).** Night-shift commuters live across a wide area, densest in North, West and Southwest
Philadelphia and the lower Northeast; the 20 densest tracts hold 13% of them. Their workplaces are far more concentrated, in Center City,
University City and the airport and port area in the south; the 20 densest tracts hold 37% of work-end night-shift workers. Many
night-shift trips therefore run from the outer neighbourhoods toward a few job centres.

**Where the two conditions overlap (section 7).** 56 tracts are in the top third on both night-shift departure density and car-free
share; they hold 20% of home-end night-shift commuters. With the 83 tracts that are top third on one and middle third on the other,
the highlighted tracts hold 48%. The overlap is a coincidence of two tract rates, not a count of car-free night-shift commuters.

**Consistency (section 8).** ACS tract totals summed to PUMAs agree with the PUMS estimates within sampling error in every PUMA.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
