"""Generate notebooks/05a_lighting.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb05a.py <notebook path>"""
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
# Step 5a: effective streetlight density

**Purpose:** Give every walk-network edge and every night stop an effective streetlight density (working lamps per 100 m, net of
311 outages) and flag the poorly lit ones. Does not depend on flows, so it can run before step 4.

**Input:** step 0 network; OpenDataPhilly street poles; 311 street-light outages (2025-11-01 to 2026-10-31); step 3 night stops

**Output:** `OUT['05a_lighting']`:
- outages: deduplicated outages with start, end, days, n_reports and location
- edge_lighting: edge_id, highway, length_m, n_lamps, outage_lamp_days, density_per_100m, outside_city, poorly_lit, data_gap
- stop_lighting: stop_id, density_per_100m, outside_city, poorly_lit

**Depends on:** step 0 (stop lighting also needs step 3)

**Method.**
- **Lamps.** A pole's lamps = `nlumin`, with missing values counted as 0 and values above 2 capped at 2.
- **Buffer.** A lamp counts for every edge within 20 m. A lamp on one side of a street therefore lights both sidewalks (OSM often
  draws each sidewalk as its own footway), while lamps in rear alleys, which are not in the walk network, count for no edge.
- **Outages.** Each outage is one lamp out for its duration and counts for edges within 20 m in the same way.
- **Density.** Effective density = (lamps × 365 − outage lamp-days) ÷ 365 ÷ (edge length + 2 × 20 m), shown per 100 m.
- **Poorly lit.** An edge with fewer than 1 working lamp per 100 m. Service roads and paths below that threshold are flagged
  `data_gap` instead: they are mostly lit by park, campus or private lights that are not in the city's pole data.
- **Stops.** A stop's density is the length-weighted mean density of the edge pieces within 50 m of the stop, with the same threshold.
- **Outside the city.** The pole data covers Philadelphia only, while the walk network and night routes reach a little beyond it.
  Edges and stops outside the city are flagged `outside_city` and are never counted as poorly lit.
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
from shapely.geometry import box

import config
from config import OUT
from src import lighting

plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": False})
POOR, GAP, LIT = "#eb6834", "#bdbcb7", "#2a78d6"
""")

md("""
## 1. Data

### Street poles
""")
code("""
poles = gpd.read_file(config.RAW / "streetlights" / "street_poles.geojson")
lamps = lighting.load_lamps()
nl = poles[config.LIGHT_COUNT_COL]
pd.Series({"poles": len(poles), "nlumin missing": nl.isna().sum(), "nlumin 0": (nl == 0).sum(), "nlumin 1": (nl == 1).sum(),
           "nlumin 2": (nl == 2).sum(), "nlumin above 2 (capped at 2)": (nl > 2).sum(),
           "poles with a lamp": len(lamps), "lamps": lamps.lamps.sum()}).to_frame("count")
""")
md("""
Poles with `nlumin` missing, by pole type. Several types are missing for every pole (for example SNP, C20, C13, TCB) and look like
signal or utility poles rather than lights, so counting missing as 0 is reasonable for them. Wood poles (WP) are the exception: about a
fifth of them have no `nlumin`. Counting those as one lamp each barely changes the result (tested while setting the method), but it
remains a limitation.
""")
code("""
poles.loc[nl.isna(), "type"].value_counts().head(8).to_frame("poles with nlumin missing")
""")
md("""
### 311 outages

Only `Street Light Outage` is used (alley lights are not on the walk network). Cases closed as `Service Not Needed` are dropped.
""")
code("""
raw311 = pd.read_csv(config.RAW / "outages_311" / f"311_light_{config.OUTAGE_WINDOW[0]}_{config.OUTAGE_WINDOW[1]}.csv")
reports = lighting.outage_durations(lighting.load_outages())
print(raw311.service_name.value_counts().to_string())
print(f"\\nStreet Light Outage reports used: {len(reports):,} (open at the end of the window: {(reports.status == 'Open').sum():,})")
""")

md("""
## 2. Outage dedup and duration

Reports within 15 m whose time spans overlap are merged into one outage, from the earliest request to the latest close. Open cases
run to the end of the window.
""")
code("""
outages = lighting.dedup_outages(reports)
lamp_days = outages.days.sum()
w_end = pd.Timestamp(config.OUTAGE_WINDOW[1], tz="UTC") + pd.Timedelta(days=1)
print(f"{len(reports):,} reports -> {len(outages):,} outages")
print(f"Median duration {outages.days.median():.0f} days; fixed within 4 weeks: {(outages.days < 28).mean():.0%}; "
      f"still open at the end of the window: {(outages.end >= w_end).mean():.0%}")
print(f"Outage lamp-days {lamp_days:,.0f} = {lamp_days / (lamps.lamps.sum() * 365):.2%} of all lamp-days in the year")
""")
md("""
Outages are small in scope and mostly short: together they take out about a quarter of one percent of the year's lamp-days, and most
are fixed within a month. Section 3 shows they move very few edges below the threshold.
""")

md("""
## 3. Effective streetlight density per edge

Each edge takes the working lamps within 20 m, divided by its length plus 20 m at each end. Figure 5A shows why a buffer is needed
and what it does, in four sample areas of different street forms (about 800 m × 800 m each):
- **Rittenhouse:** OSM draws each sidewalk as its own footway. A lamp on one side of the street lights both sidewalks, and the buffer
  counts it for both.
- **Point Breeze:** the rows of lamps inside the blocks are rear-alley lights. The alleys are not in the walk network, so these lamps
  count for no edge.
- **Bustleton:** a suburban street pattern with apartment-complex roads and parking aisles (gray: service roads, a data gap).
- **Kensington:** an older industrial grid; the gray roads in the middle are a campus with its own lighting.
""")
code("""
edges = gpd.read_parquet(OUT["00_network"]["edges"])
boundary = gpd.read_parquet(OUT["00_network"]["boundary"])
city = boundary.union_all()
el = lighting.edge_lighting(edges, lamps, outages, city)
low = (el.density_per_100m < config.POORLY_LIT_PER_100M).to_numpy()
col = np.where(~low, LIT, np.where(el.data_gap, GAP, POOR))
street = ~edges.highway.isin(config.LIGHT_DATA_GAP_HIGHWAY).to_numpy() & ~el.outside_city.to_numpy()  # city streets and sidewalks
LEGEND = [Line2D([], [], color=POOR, lw=3, label="Poorly lit (under 1 lamp per 100 m)"),
          Line2D([], [], color=GAP, lw=3, label="Service road or path under 1 per 100 m (lighting data gap)"),
          Line2D([], [], color=LIT, lw=3, label="Lit")]
sites = {"Rittenhouse (Center City)": (-75.1715, 39.9490), "Point Breeze (South Philadelphia)": (-75.1760, 39.9330),
         "Bustleton (Northeast)": (-75.0420, 40.0830), "Kensington": (-75.1300, 39.9900)}
fig, axs = plt.subplots(2, 2, figsize=(13, 13.5))
for ax, (name, (lon, lat)) in zip(axs.flat, sites.items()):
    c = gpd.GeoSeries(gpd.points_from_xy([lon], [lat]), crs=config.CRS_WGS84).to_crs(config.CRS).iloc[0]
    b = box(c.x - 1300, c.y - 1300, c.x + 1300, c.y + 1300)
    m = edges.intersects(b).to_numpy()
    edges[m].plot(ax=ax, color=col[m], lw=1.4)
    lamps[lamps.within(b)].plot(ax=ax, color="0.15", markersize=3, zorder=3)
    ax.set_xlim(b.bounds[0], b.bounds[2]); ax.set_ylim(b.bounds[1], b.bounds[3]); ax.set_axis_off()
    share = el.length_m[m & low & street].sum() / el.length_m[m & street].sum()
    ax.set_title(f"{name}: {share:.0%} of street length poorly lit", fontsize=10)
fig.legend(handles=LEGEND + [Line2D([], [], marker="o", ls="", color="0.15", ms=3, label="Lamp")], loc="lower center", ncol=4, frameon=False)
fig.suptitle("Figure 5A. How lamps are counted: each edge takes the working lamps within 20 m")
fig.tight_layout(rect=(0, 0.03, 1, 0.98))
""")
md("""
Citywide, by road type. Edges outside the city (the walk network reaches a little beyond it, but the pole data does not) are left out.
""")
code("""
print(f"Edges outside the city: {el.outside_city.mean():.1%} of edges")
el_in = el[~el.outside_city]
L = el_in.length_m.sum()
print(f"Poorly lit: {el_in.length_m[el_in.poorly_lit].sum() / L:.1%} of city network length; "
      f"data gap: {el_in.length_m[el_in.data_gap].sum() / L:.1%}")
main = ["residential", "footway", "tertiary", "secondary", "primary", "trunk", "service", "path"]
g = el_in[el_in.highway.isin(main)].groupby("highway")
pd.DataFrame({"km": g.length_m.sum() / 1000,
              "poorly_lit_%": 100 * g.apply(lambda d: d.length_m[d.poorly_lit].sum() / d.length_m.sum()),
              "data_gap_%": 100 * g.apply(lambda d: d.length_m[d.data_gap].sum() / d.length_m.sum()),
              "median_density": g.density_per_100m.median()}).loc[main].round(1)
""")
code("""
static = 100 * el.n_lamps / (el.length_m + 2 * config.LAMP_BUFFER_M)
print(f"Edges within 20 m of an outage: {(el.outage_lamp_days > 0).sum():,}; "
      f"pushed below 1 lamp per 100 m by outages: {((static >= 1) & (el.density_per_100m < 1)).sum():,}")
""")
md("""
Where the poorly lit streets are: share of street and sidewalk length (service roads and paths left out) below the threshold, by tract.
""")
code("""
tracts = gpd.read_parquet(OUT["02_place"]["tract_bivariate"])[["tract_geoid", "geometry"]]
mid = gpd.GeoDataFrame(el[street], geometry=edges.geometry[street].interpolate(0.5, normalized=True), crs=config.CRS)
mid = gpd.sjoin(mid, tracts, predicate="within")
t = mid.assign(pl=mid.length_m * mid.poorly_lit).groupby("tract_geoid")[["pl", "length_m"]].sum()
tracts["share"] = tracts.tract_geoid.map(100 * t.pl / t.length_m)
RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]
BREAKS, LABELS = [5, 10, 20, 40], ["Under 5%", "5–10%", "10–20%", "20–40%", "40% or more"]
fig, ax = plt.subplots(figsize=(10, 9))
tracts.plot(ax=ax, color=[RAMP[i] for i in np.digitize(tracts.share.fillna(0), BREAKS)], edgecolor=(1, 1, 1, 0.35), linewidth=0.2)
ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(RAMP, LABELS)], title="Poorly lit street length",
          loc="lower right", frameon=False, fontsize=9)
ax.set_axis_off()
ax.set_title("Figure 5B. Share of street and sidewalk length with under 1 working lamp per 100 m")
fig.tight_layout()
""")

md("""
## 4. Stop lighting

A stop's lighting is the length-weighted mean effective density of the edge pieces within 50 m of it. A stop is poorly lit when that
mean is below 1 working lamp per 100 m, the same threshold as for edges. Stops outside the city have no pole data and are not rated.
""")
code("""
owl_stops = gpd.read_parquet(OUT["03_service"]["owl_stops"]).to_crs(config.CRS)
sl = lighting.stop_lighting(owl_stops, edges, el, city)
sin = sl[~sl.outside_city]
print(f"Night stops outside the city: {sl.outside_city.sum():,}")
print(f"{sin.poorly_lit.sum():,} of {len(sin):,} night stops in the city are poorly lit ({sin.poorly_lit.mean():.1%}); "
      f"median density {sin.density_per_100m.median():.1f} per 100 m; stops with no edge within 50 m: {sin.density_per_100m.isna().sum()}")
s = owl_stops.merge(sl, on="stop_id")
s = s[~s.outside_city]
fig, ax = plt.subplots(figsize=(10, 9))
boundary.plot(ax=ax, color="#e9e8e4")
s[~s.poorly_lit].plot(ax=ax, color=GAP, markersize=2)
s[s.poorly_lit].plot(ax=ax, color=POOR, markersize=9)
ax.legend(handles=[Line2D([], [], marker="o", ls="", color=POOR, label=f"Poorly lit ({s.poorly_lit.sum():,} stops)"),
                   Line2D([], [], marker="o", ls="", color=GAP, ms=3, label="Other night stops")],
          loc="lower right", frameon=False, fontsize=9)
ax.set_axis_off()
ax.set_title("Figure 5C. Poorly lit night stops")
fig.tight_layout()
""")

md("""
## 5. Lighting where night access is slowest

Step 4 found the longest night access times (walk + schedule delay, where night-shift commuters live) in three places: the northwest
cluster, the Northeast north of Roosevelt Boulevard, and the island southwest of City Hall. Kensington, a dense older neighbourhood
with average access, is shown for comparison. Areas are defined as in step 4:
- **Northwest:** tracts with a mean of 40 minutes or more, more than 3 km west and 4 km north of City Hall.
- **Northeast, north of Roosevelt Blvd:** Somerton, Bustleton, Fox Chase, Rhawnhurst, Oxford Circle, Lawndale, Burholme,
  Crescentville and Pennypack Park (OpenDataPhilly neighbourhoods).
- **Island southwest of City Hall:** tracts within 4 km southwest of City Hall with a mean of 30 minutes or more.
- **Kensington:** West, East, Upper and Old Kensington.

The four panels are drawn at different scales so that each area fills its panel.
""")
code("""
nodes = gpd.read_parquet(OUT["00_network"]["nodes"])
home = pd.read_parquet(OUT["04_access"]["home"])
home = home[home.access_min.notna()]
nbh = gpd.read_file(config.RAW / "neighborhoods" / "philadelphia-neighborhoods.geojson").to_crs(config.CRS)
home["t"] = home.node_id.map(gpd.sjoin(nodes[["node_id", "geometry"]], tracts, predicate="within").set_index("node_id").tract_geoid)
tt = tracts.set_index("tract_geoid")
g = home.assign(aw=home.access_min * home.w_total, ww=home.walk_min * home.w_total).groupby("t")[["aw", "ww", "w_total"]].sum()
tt["mean"], tt["commuters"] = g.aw / g.w_total, g.w_total
pt = tt.representative_point()
tt["nbh"] = gpd.sjoin(gpd.GeoDataFrame(geometry=pt), nbh[["MAPNAME", "geometry"]], predicate="within").MAPNAME.groupby(level=0).first()
ch = gpd.GeoSeries(gpd.points_from_xy([-75.1636], [39.9524]), crs=config.CRS_WGS84).to_crs(config.CRS).iloc[0]
dx, dy = (pt.x - ch.x) / config.FT_PER_M / 1000, (pt.y - ch.y) / config.FT_PER_M / 1000
NE_NORTH = ["Somerton", "Bustleton", "Fox Chase", "Rhawnhurst", "Oxford Circle", "Lawndale", "Burholme", "Crescentville", "Pennypack Park"]
AREAS = {"Northwest": tt[(tt["mean"] >= 40) & (dx < -3) & (dy > 4)],
         "Northeast, north of Roosevelt Blvd": tt[tt.nbh.isin(NE_NORTH)],
         "Island southwest of City Hall": tt[(dx < 0) & (dy < 0) & (np.hypot(dx, dy) < 4) & (tt["mean"] >= 30) & (tt.commuters >= 5)],
         "Kensington": tt[tt.nbh.isin(["West Kensington", "East Kensington", "Upper Kensington", "Old Kensington"])]}
rows = {}
for name, a in AREAS.items():
    gg, mm = g.loc[g.index.isin(a.index)].sum(), mid[mid.tract_geoid.isin(a.index)]
    ss = s[s.within(a.union_all())]
    rows[name] = {"tracts": len(a), "access_min": gg.aw / gg.w_total, "walk_min": gg.ww / gg.w_total,
                  "poorly_lit_street_%": 100 * mm.length_m[mm.poorly_lit].sum() / mm.length_m.sum(),
                  "night_stops": len(ss), "poorly_lit_stops": int(ss.poorly_lit.sum())}
area_stats = pd.DataFrame(rows).T
fig, axs = plt.subplots(2, 2, figsize=(13, 13.5))
for ax, (name, a) in zip(axs.flat, AREAS.items()):
    shape = a.union_all()
    m = (mid.tract_geoid.isin(a.index)).reindex(el.index, fill_value=False).to_numpy() | (el.data_gap.to_numpy() & edges.intersects(shape).to_numpy())
    edges[m].plot(ax=ax, color=col[m], lw=0.9)
    gpd.GeoSeries([shape], crs=config.CRS).boundary.plot(ax=ax, color="0.1", lw=1)
    ss = s[s.within(shape)]
    if ss.poorly_lit.any():
        ss[ss.poorly_lit].plot(ax=ax, color=POOR, edgecolor="0.1", markersize=40, zorder=4)
    ax.set_axis_off()
    ax.set_title(name, fontsize=11)
fig.legend(handles=LEGEND + [Line2D([], [], marker="o", ls="", color=POOR, mec="0.1", label="Poorly lit night stop")],
           loc="lower center", ncol=4, frameon=False)
fig.suptitle("Figure 5D. Lighting in the areas with the slowest night access, and Kensington for comparison")
fig.tight_layout(rect=(0, 0.03, 1, 0.98))
""")
code("""
pd.DataFrame({"Night access (min)": area_stats.access_min.round(0).astype(int),
              "Walk to stop (min)": area_stats.walk_min.round(0).astype(int),
              "Poorly lit street length": area_stats["poorly_lit_street_%"].map("{:.0f}%".format),
              "Poorly lit night stops": [f"{p:.0f} of {n:.0f}" for p, n in zip(area_stats.poorly_lit_stops, area_stats.night_stops)]})
""")
md("""
Lighting adds to the access problem in two of the three slow areas, and not in the third:
- **Northwest:** the worst lit of the four, with 12% of street length poorly lit. Much of it is the hilly, wooded land along the
  Wissahickon, where most paths are a data gap (gray). Four of its 21 night stops are poorly lit, at the Wissahickon Transit Center.
  Here a long walk, a long wait and dark streets come together.
- **Northeast, north of Roosevelt Blvd:** 6% of street length is poorly lit, close to the city average, but 19 of its 433 night stops
  are, a third of all poorly lit stops in the city, about half of them along Bustleton Avenue.
- **Island southwest of City Hall:** as well lit as Kensington (4% of street length, no poorly lit stop). Its problem is the schedule
  delay alone.
""")

md("""
## 6. Checks

Share of lamps that count for no edge (farther than 20 m from the walk network), by pole type. Alley lights (AEL) should dominate.
""")
code("""
near = gpd.sjoin(lamps[["geometry"]], edges[["geometry"]], predicate="dwithin", distance=config.m_to_ft(config.LAMP_BUFFER_M)).index.unique()
far = ~lamps.index.isin(near)
print(f"Lamps beyond 20 m of every edge: {far.sum():,} of {len(lamps):,} ({far.mean():.1%})")
lamps[far]["type"].value_counts().head(5).to_frame("lamps beyond 20 m")
""")
md("""
Where the threshold sits: the share of street and sidewalk length (service roads and paths left out) below 1 working lamp per 100 m,
and the length-weighted quartiles of density.
""")
code("""
st = el[street].sort_values("density_per_100m")
cum = st.length_m.cumsum() / st.length_m.sum()
print(f"Below 1 per 100 m: {st.length_m[st.poorly_lit].sum() / st.length_m.sum():.1%} of street and sidewalk length")
print("Length-weighted quartiles:", [round(float(st.density_per_100m[cum >= q].iloc[0]), 2) for q in (0.25, 0.5, 0.75)])
""")

md("""
## 7. Save
""")
code("""
outages.to_parquet(OUT["05a_lighting"]["outages"])
el.to_parquet(OUT["05a_lighting"]["edge_lighting"])
sl.to_parquet(OUT["05a_lighting"]["stop_lighting"])
print("saved")
""")

md("""
## 8. Summary

**Lamps, not outages, decide where it is dark (sections 1–3).** The city's pole data holds 127,620 poles with at least one lamp
(130,075 lamps). Outages are small in scope and mostly short: 3,713 Street Light Outage reports merge into 2,928 outages with a median
length of 16 days, 62% fixed within four weeks. Together they take out only 0.26% of the year's lamp-days and push just 139 edges
below the threshold.

**Most of the city's streets are lit (section 3).** Only 8.5% of street and sidewalk length in the city has fewer than 1 working lamp
per 100 m: 2.1% of residential streets, 3–4% of larger roads and 12% of footways. Service roads and paths mostly fall below the
threshold (66% and 91% of their length), but that is a data gap rather than darkness: park, campus and private lights are not in the
pole data. Poorly lit streets sit at the city's edges, mostly in parks, industrial land and along the riverfront (figure 5B); the
dense rowhouse grid of the core is almost all well lit.

**Few night stops are poorly lit (section 4).** 56 of the 4,431 night stops in the city (1.3%) have fewer than 1 working lamp per
100 m within 50 m. Many are along Bustleton Avenue and Frankford Avenue in the Northeast; others are off-street stops such as the
airport terminals, transit centers and shopping plazas, which are likely lit by their owners. The 353 night stops outside the city
have no pole data and are not rated.

**Where access is slowest, lighting is worst in the northwest (section 5).** The northwest cluster, with the longest night access
(49 minutes), also has the most poorly lit streets of the areas compared (12%) and four poorly lit stops at the Wissahickon Transit
Center. North of Roosevelt Boulevard, streets are lit about as well as the city average, but a third of the city's poorly lit night
stops are there. The island southwest of City Hall is as well lit as Kensington: its slow access comes from schedule delay alone.

**Limitations.** Poles with no `nlumin` count as 0, including about 23,000 wood poles; park, campus and private lights are missing,
and some park walkways are tagged as footways, so part of the poorly lit footway length may be a data gap; an outage report is
treated as one lamp out from request to close, and a closed case is not always a repaired lamp.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
