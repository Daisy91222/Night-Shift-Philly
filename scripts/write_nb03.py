"""Generate notebooks/03_night_service.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb03.py <notebook path>"""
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
# Step 3: night service (GTFS)

**Purpose:** Build the night "stop × route × direction" table: trips and headway of each route at each stop. Routes at the same stop
are not combined, so step 6 can remove single routes.

**Input:** SEPTA GTFS (`google_bus` feed: bus, Owl bus, subway, trolley and trackless trolley; Regional Rail is a separate feed and is
not used); `OUT['00_network']['boundary']`

**Output:** `OUT['03_service']`:
- stop_routes: stop_id, route_id, route_short_name, route_type, direction_id, n_trips, n_deep, headway_min (night service only)
- owl_stops: one row per stop with night service: name, routes, best single-route headway, geometry
- day_stops: one row per stop with daytime service, same columns, for the day vs night comparison in step 4

**Depends on:** step 0 (city boundary)

**Night rule.** A stop × route × direction counts as night service when, on the representative weekday, it has at least
`OWL_MIN_TRIPS` = 3 boardings in 00:00–04:59 **and** at least `OWL_MIN_DEEP_TRIPS` = 2 of them in 01:00–03:59. The second condition
drops routes whose only trips are the last runs just after midnight and the first runs after 4 a.m.: they do not give steady service
through the night. Headway = 300 min ÷ trips in the window.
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

import config
from config import OUT
from src import gtfs

MODE = {"3": "bus", "0": "trolley", "1": "subway", "11": "trackless trolley"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "0.92", "axes.axisbelow": True})
""")
md("""
## 1. Data and representative day

The representative weekday is `config.GTFS_SERVICE_DATE` (Wednesday 18 November 2026). Night trips after midnight usually belong to
the previous service day, so the service_ids of both days are needed.
""")
code("""
feed = gtfs.read_feed(config.RAW / "gtfs" / "google_bus")
date = config.GTFS_SERVICE_DATE
prev = (pd.Timestamp(date) - pd.Timedelta(days=1)).strftime("%Y%m%d")
for d in [prev, date]:
    ids = gtfs.active_service_ids(feed, d)
    print(f"{d}: {len(ids)} service_ids, {feed['trips'].service_id.isin(ids).sum():,} trips")
print("Routes by type:", feed["routes"].route_type.map(MODE).value_counts().to_dict())
""")
md("""
## 2. Night boardings

GTFS writes after-midnight times as `24:00:00` or later (e.g. `25:30:00` = 1:30 a.m.). Times are converted to seconds since the start
of the service day; boardings at 00:00–04:59 on the representative day come from that day's trips at 0–5 h and from the previous day's
trips at 24–29 h. Stops where boarding is not allowed (`pickup_type = 1`) are dropped.
""")
code("""
night = gtfs.window_boardings(feed, date, config.NIGHT_START_S, config.NIGHT_END_S)
from_prev = night.sec >= 24 * 3600
print(f"{len(night):,} night boardings: {(~from_prev).sum():,} from {date}'s trips, {from_prev.sum():,} from {prev}'s trips "
      f"(written as 24:00 or later)")
""")
md("""
## 3. Stop × route × direction table and the night rule

Only stops inside the walk network's area (city boundary + `NETWORK_BUFFER_M`) are kept, because step 4 reaches stops over that network.
""")
code("""
stops = gpd.GeoDataFrame(feed["stops"][["stop_id", "stop_name"]],
                         geometry=gpd.points_from_xy(feed["stops"].stop_lon.astype(float), feed["stops"].stop_lat.astype(float)),
                         crs=config.CRS_WGS84).to_crs(config.CRS)
area = gpd.read_parquet(OUT["00_network"]["boundary"]).to_crs(config.CRS).buffer(config.m_to_ft(config.NETWORK_BUFFER_M)).iloc[0]
in_area = set(stops.stop_id[stops.within(area)])

all_night = gtfs.stop_route_trips(night)
all_night = all_night[all_night.stop_id.isin(in_area)]
enough = all_night.n_trips >= config.OWL_MIN_TRIPS
steady = all_night.n_deep >= config.OWL_MIN_DEEP_TRIPS
stop_routes = all_night[enough & steady].reset_index(drop=True)
print(f"Stop × route × direction with any night boarding: {len(all_night):,}")
print(f"  ≥ {config.OWL_MIN_TRIPS} trips in 00:00–04:59: {enough.sum():,}")
print(f"  ...and ≥ {config.OWL_MIN_DEEP_TRIPS} in 01:00–03:59 (night service): {len(stop_routes):,} "
      f"on {stop_routes.route_short_name.nunique()} routes at {stop_routes.stop_id.nunique():,} stops")
""")
md("""
Routes that lose stop × directions to the deep-night condition (they have ≥ 3 trips but fewer than 2 between 01:00 and 03:59 there):
""")
code("""
lost = all_night[enough & ~steady]
(lost.groupby(["route_short_name", "route_type"]).size().rename("stop_directions_dropped").reset_index()
 .assign(mode=lambda d: d.route_type.map(MODE)).drop(columns="route_type")
 .sort_values("stop_directions_dropped", ascending=False).reset_index(drop=True))
""")
md("""
Night service by route: stop × directions that qualify and the median headway across them.
""")
code("""
by_route = (stop_routes.groupby(["route_short_name", "route_type"])
            .agg(stop_directions=("stop_id", "size"), median_trips=("n_trips", "median"), median_headway_min=("headway_min", "median"))
            .reset_index().assign(mode=lambda d: d.route_type.map(MODE)).drop(columns="route_type")
            .sort_values("median_headway_min").reset_index(drop=True))
by_route.round(1)
""")
md("""
## 4. Check scenario route names

Step 6 removes routes by `route_short_name`; every name in `config.SCENARIOS` must be present in the night table.
""")
code("""
for name, kw in config.SCENARIOS.items():
    for r in kw.get("drop_routes", []):
        n = (stop_routes.route_short_name == r).sum()
        assert n > 0, f"{name}: {r} has no night service"
        print(f"{name}: {r} serves {n} stop × directions, all kept by the night rule: "
              f"{n == (all_night.route_short_name == r).sum()}")
""")
md("""
## 5. Daytime stops

For the day vs night coverage comparison in step 4. Same yardstick as the night rule: at least `DAY_MIN_TRIPS` = 3 boardings of one
route and direction in 10:00–14:59, a window of the same 5-hour length.
""")
code("""
day = gtfs.stop_route_trips(gtfs.window_boardings(feed, date, config.DAY_START_S, config.DAY_END_S))
day = day[day.stop_id.isin(in_area) & (day.n_trips >= config.DAY_MIN_TRIPS)]


def stop_table(sr):
    \"\"\"One row per stop: its routes, the number of routes and the best single-route headway.\"\"\"
    t = sr.groupby("stop_id").agg(routes=("route_short_name", lambda s: ", ".join(sorted(set(s)))),
                                  n_routes=("route_short_name", "nunique"), best_headway_min=("headway_min", "min"))
    return stops.merge(t.reset_index(), on="stop_id")


owl_stops, day_stops = stop_table(stop_routes), stop_table(day)
both = owl_stops.stop_id.isin(day_stops.stop_id).sum()
print(f"Day stops: {len(day_stops):,}; night stops: {len(owl_stops):,} ({len(owl_stops) / len(day_stops):.0%} of day stops); "
      f"night stops without daytime service: {len(owl_stops) - both}")
print(f"Median best headway: day {day_stops.best_headway_min.median():.0f} min, night {owl_stops.best_headway_min.median():.0f} min")
""")
md("""
## 6. Figures

**Figure 3A.** Stops with night service, by the best headway of a single route (darker = more frequent). Gray dots are stops served
only in the daytime.
""")
code("""
BINS = [0, 15, 30, 60, np.inf]
SHADES = ["#143c70", "#2a78d6", "#5f9be0", "#8db5e8"]  # step 1 "all night shift" blue, dark = frequent
NAMES = ["15 min or less", "15–30 min", "30–60 min", "Over 60 min"]
boundary = gpd.read_parquet(OUT["00_network"]["boundary"]).to_crs(config.CRS)
cls = pd.cut(owl_stops.best_headway_min, BINS, labels=False)

fig, ax = plt.subplots(figsize=(8, 9))
boundary.boundary.plot(ax=ax, color="0.6", linewidth=0.8)
day_stops[~day_stops.stop_id.isin(owl_stops.stop_id)].plot(ax=ax, color="#d6d5d0", markersize=2)
for i in range(len(SHADES))[::-1]:
    owl_stops[cls == i].plot(ax=ax, color=SHADES[i], markersize=4)
ax.set_axis_off()
ax.set_title(f"Stops with night service ({len(owl_stops):,} of {len(day_stops):,} daytime stops)")
ax.legend(handles=[Line2D([], [], ls="", marker="o", color=c, label=n) for c, n in zip(SHADES, NAMES)]
          + [Line2D([], [], ls="", marker="o", color="#d6d5d0", label="Daytime service only")],
          title="Best headway, 00:00–04:59", loc="lower right", frameon=False, fontsize=9);
""")
md("""
**Figure 3A-2.** Two views of night service density, for comparison with 3A. Left: a smoothed surface of night trips at nearby stops
(kernel density of each stop's trips, all routes added). Right: each night route pattern drawn along its street path, wider and
darker with more night trips. The left map shows where service is concentrated; the right one shows which lines carry it.
""")
code("""
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MPath
from scipy.stats import gaussian_kde
from shapely.geometry import LineString

city = boundary.geometry.union_all()
pts = owl_stops.assign(trips=owl_stops.stop_id.map(stop_routes.groupby("stop_id").n_trips.sum()))
pts = pts[pts.within(city)]
xmin, ymin, xmax, ymax = boundary.total_bounds
gx, gy = np.meshgrid(np.linspace(xmin, xmax, 300), np.linspace(ymin, ymax, 300))
z = gaussian_kde(np.vstack([pts.geometry.x, pts.geometry.y]), weights=pts.trips, bw_method=0.04)(
    np.vstack([gx.ravel(), gy.ravel()])).reshape(gx.shape)

# Night trips per route pattern (GTFS shape), night-service routes and directions only
keep = stop_routes[["route_id", "direction_id"]].drop_duplicates()
per_shape = night.merge(keep).drop_duplicates("trip_id").groupby("shape_id").size()
sh = pd.read_csv(config.RAW / "gtfs" / "google_bus" / "shapes.txt", dtype={"shape_id": str})
sh = sh[sh.shape_id.isin(per_shape.index)].sort_values(["shape_id", "shape_pt_sequence"])
lines = gpd.GeoDataFrame({"shape_id": per_shape.index},
                         geometry=[LineString(g[["shape_pt_lon", "shape_pt_lat"]].to_numpy()) for _, g in sh.groupby("shape_id")],
                         crs=config.CRS_WGS84).to_crs(config.CRS).assign(trips=lambda d: d.shape_id.map(per_shape)).sort_values("trips")
lines = gpd.clip(lines, city)  # draw inside the city only, as on the left

RAMP = ["#8db5e8", "#5f9be0", "#2a78d6", "#1f5ba6", "#143c70"]
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 9))
for ax in (ax1, ax2):
    boundary.boundary.plot(ax=ax, color="0.6", linewidth=0.8)
    ax.set_xlim(xmin, xmax); ax.set_ylim(ymin, ymax); ax.set_axis_off()

cmap = LinearSegmentedColormap.from_list("night", ["#e3edf9", "#8db5e8", "#2a78d6", "#143c70"])
cs = ax1.contourf(gx, gy, z / z.max(), levels=np.linspace(0.05, 1, 9), cmap=cmap)
poly = city if city.geom_type == "Polygon" else max(city.geoms, key=lambda g: g.area)
clip = PathPatch(MPath(np.asarray(poly.exterior.coords)[:, :2]), transform=ax1.transData, facecolor="none", edgecolor="none")
ax1.add_patch(clip)
cs.set_clip_path(clip)
ax1.set_title("Where night service is concentrated")
ax1.legend(handles=[Patch(color=cmap(v), label=l) for v, l in [(0.15, "Low"), (0.55, "Medium"), (0.95, "High")]],
           title="Night trips nearby", loc="lower right", frameon=False, fontsize=9)

cls = np.digitize(lines.trips, [4, 8, 12, 20])
lines.plot(ax=ax2, color=[RAMP[i] for i in cls], linewidth=0.6 + cls * 0.7)
ax2.set_title("Which lines carry it")
ax2.legend(handles=[Line2D([], [], color=c, lw=0.6 + i * 0.7, label=l)
                    for i, (c, l) in enumerate(zip(RAMP, ["3 trips", "4–7", "8–11", "12–19", "20 or more"]))],
           title="Night trips per route pattern", loc="lower right", frameon=False, fontsize=9)
fig.suptitle("Night service density, 00:00–04:59")
fig.tight_layout();
""")
md("""
**Figure 3B.** Median night headway of the two Owl bus routes that replace the subway overnight, across their stops. Headways of the
other routes are counted in 3C.
""")
code("""
OWL = ["B1 OWL", "L1 OWL"]
p = by_route.set_index("route_short_name").loc[OWL[::-1], "median_headway_min"]
fig, ax = plt.subplots(figsize=(6, 1.8))
ax.barh(np.arange(2), p, 0.6, color="#2a78d6")
for yi, v in enumerate(p):
    ax.text(v + 0.3, yi, f"{v:.0f} min", va="center", fontsize=9)
ax.set_yticks(np.arange(2), p.index)
ax.set_xlim(0, p.max() * 1.25)
ax.set_xticks([])
ax.grid(False)
ax.spines["bottom"].set_visible(False)
ax.set_title("Median night headway of the Owl bus routes")
fig.tight_layout()
""")
md("""
**Figure 3C.** How many routes run at each median night headway, Owl bus routes excluded. The x axis is to scale; the three most common headways are highlighted.
""")
code("""
other = by_route[~by_route.route_short_name.isin(OWL)]
counts = other.median_headway_min.round().astype(int).value_counts().sort_index()
fig, ax = plt.subplots(figsize=(8, 3.5))
PEAKS = [30, 75, 100]  # the three most common headways
ax.plot(counts.index, counts, color="#a9c9ef", lw=2, marker="o", ms=4)
ax.plot(PEAKS, counts[PEAKS], ls="", marker="o", ms=8, color="#2a78d6")
for x in PEAKS:
    ax.text(x, counts[x] + 0.6, str(counts[x]), ha="center", va="bottom", fontsize=9)
ax.set_xticks(PEAKS)
ax.set_xlim(10, 108)
ax.set_ylim(0, counts.max() * 1.2)
ax.set_yticks([])
ax.spines["left"].set_visible(False)
ax.grid(False)
ax.set_xlabel("Median night headway (minutes)", color="0.55")
ax.tick_params(axis="x", colors="0.55")
ax.spines["bottom"].set_color("0.75")
ax.set_title("Bus count of routes by median night headway")
fig.tight_layout()
counts.rename("routes").rename_axis("median_headway_min").to_frame().T
""")
md("""
## 7. Save
""")
code("""
stop_routes.to_parquet(OUT["03_service"]["stop_routes"])
owl_stops.to_parquet(OUT["03_service"]["owl_stops"])
day_stops.to_parquet(OUT["03_service"]["day_stops"])
for f in OUT["03_service"].values():
    print(f.name, f"{f.stat().st_size / 1e6:.1f} MB")
""")
md("""
## 8. Summary

**Night boardings (sections 1–2).** On the representative weekday there are 51,466 boardings between midnight and 4:59 a.m.; more than
half (27,744) come from the previous service day's trips, written as 24:00 or later.

**Night rule (section 3).** Of 9,524 stop × route × directions with any night boarding inside the network area, 6,574 have at least 3
trips and 5,513 also have at least 2 trips between 1:00 and 3:59 a.m. These 5,513 are the night service: 65 routes at 4,784 stops.
The deep-night condition removes the subway lines B1 and L1, which only have last trains after midnight and first trains after 4 a.m.,
and the stops where routes such as 48, 65, 59 and 61 stop running between 1 and 4 a.m.

**Owl routes and headways (sections 3–4, figures 3B and 3C).** B1 OWL and L1 OWL, the buses that replace the subway overnight, are
the most frequent night routes, with median headways of 14 and 17 minutes, and all of their stops pass the rule, so scenarios
`no_b1_owl` and `no_l1_owl` can run. Most other routes are far less frequent: only 12 of the 65 routes run every 30 minutes or better,
and 37 run every 60 minutes or less often. Among the 63 routes other than the Owl buses, the most common median headways are 75 and
100 minutes (14 routes each), followed by 30 minutes (9 routes).

**Where night service is (figures 3A and 3A-2).** Night service is densest in Center City. Stops on Market Street have the most night
trips (median 15 per stop); stops on Broad Street, Roosevelt Boulevard and the West Philadelphia trolley lines follow with about 10,
against 7 for the median night stop. Roosevelt Boulevard stands out on the maps because two routes (14 and 82) share one long,
continuous corridor. The busiest single lines are the B1 OWL on Broad Street and the L1 OWL on Market Street and Frankford.

**Day vs. night (section 5).** 8,495 stops have daytime service; 4,784 (56%) also have night service. The median stop's best single
route comes every 18 minutes by day and every 50 minutes at night. 29% of night stops have a route every 30 minutes or better; 25%
wait more than an hour.
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
