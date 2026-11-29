"""Replace the Chinese markdown/code cells of skeleton notebooks 03–06 with English. Usage: python translate_skeletons.py <repo root>"""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
T = {
    "03_night_service.ipynb": {
        0: """# Step 3: night service (GTFS)

**Purpose:** Build the night "stop × route" table: trips and headway of each route at each stop; routes at the same stop are not combined.

**Input:** SEPTA bus GTFS

**Output:** `OUT['03_service']`: stop_routes (stop × route), owl_stops, day_stops

**Depends on:** nothing (can run in parallel with steps 1 and 2)""",
        2: """## 1. Data and representative day

Fix the representative weekday (config.GTFS_SERVICE_DATE) and find the service_ids running that day and the day before.""",
        4: """## 2. Convert after-midnight times

Convert times such as `25:30:00` to seconds first, then test whether they fall in 00:00–04:59.""",
        6: """## 3. Stop × route table

headway = 300 ÷ the route's trips in the window; kept at route level so step 6 can remove routes.""",
        8: """## 4. Check scenario route names

Confirm how B1 OWL and L1 OWL are written in routes.txt and that they match config.SCENARIOS.""",
        10: """## 5. Daytime stops

Used for the day vs night coverage comparison in step 4.""",
        12: """## 6. Figures

Map of Owl stops and routes; headway of each route.""",
    },
    "04_access.ipynb": {
        0: """# Step 4: access (baseline)

**Purpose:** For each home-end and work-end node: which stop and route it uses, and its walk time and schedule delay.

**Input:** step 0 network; step 2 nodes; step 3 stop × route table

**Output:** `OUT['04_access']`: home, work, coverage

**Depends on:** steps 0, 2, 3""",
        2: """## 1. Load network and stops

Rebuild the pandana network from parquet; attach stops to their nearest node.""",
        4: """## 2. Stop and route choice

3 nearest stops → expand to every route serving them → pick the pair with the smallest walk + 0.5 × single-route headway.""",
        6: """## 3. Coverage: day vs night

Share of commuters with a stop within an 800 m walk.""",
        8: """## 4. Detour ratio

Network distance ÷ straight-line distance; find detour hotspots.""",
        10: """## 5. Figures

Access-time maps (home end, work end); coverage gaps; detour hotspots.""",
    },
    "05a_lighting.ipynb": {
        0: """# Step 5a: effective streetlight density

**Purpose:** Compute effective streetlight density for every edge and every Owl stop and flag poorly lit ones. Does not depend on flows, so it can run early.

**Input:** step 0 network; streetlight locations; 311 streetlight outages (2025-11 to 2026-10); step 3 stops

**Output:** `OUT['05a_lighting']`: outages, edge_lighting, stop_lighting

**Depends on:** step 0 (stop lighting also needs step 3)""",
        2: """## 1. Data

First verify the streetlight dataset name, the 311 service category names and the time fields.""",
        4: """## 2. Outage dedup and duration

Merge reports within 15 m with overlapping times; duration = closed − requested, open cases cut at the window end.""",
        6: """## 3. Snap lights and outages to edges

Convert distances to feet (config.m_to_ft).""",
        8: """## 4. Effective streetlight density per edge

(poles × 365 − outage pole-days) ÷ 365 ÷ length; the lowest 25% are poorly lit.""",
        10: """## 5. Stop lighting

All edges within 50 m (initial value) of a stop, weighted by length.""",
        12: """## 6. Figures

Citywide map of effective streetlight density; distribution of outage durations.""",
    },
    "05b_corridors.ipynb": {
        0: """# Step 5b: commute corridors (baseline)

**Purpose:** Shortest path from each node to its chosen stop, with commuters accumulated onto edges; poorly lit walking distance for each commuter.

**Input:** step 0 network; step 2 nodes; step 4 choices; step 5a lighting

**Output:** `OUT['05b_corridors']`: edge_flows, commuter_safety

**Depends on:** steps 0, 2, 4, 5a""",
        2: "## 1. Shortest paths and flows",
        4: """## 2. Safety metrics

Walking distance on poorly lit edges; whether the chosen stop is poorly lit.""",
        6: """## 3. Figures

Night walking corridors: line width = commuters, color = effective streetlight density.""",
    },
    "06_scenarios.ipynb": {
        0: """# Step 6: service-reduction scenarios

**Purpose:** The four scenarios only change the stop × route table; re-run steps 4 and 5b and compare the change in efficiency and safety.

**Input:** outputs of steps 0, 2, 3, 5a

**Output:** `OUT['06_scenarios']`: results, summary

**Depends on:** steps 0, 2, 3, 4, 5a, 5b""",
        2: """## 1. Scenario definitions

config.SCENARIOS: baseline, doubled headways, remove B1 OWL, remove L1 OWL.""",
        4: """## 2. Run each scenario

Home end and work end (with / without healthcare) are computed separately.""",
        6: """## 3. Compare with baseline

Efficiency: change in access_min; safety: change in poorly lit walking and stop lighting. Aggregated by commuter, stop and neighborhood.""",
        8: """## 4. Vulnerability

Dependence (car-free commuting) shown next to exposure (scenario change), not combined into an index.""",
        10: """## 5. Export for the website and dashboard

Lightweight files are written to data/web/.""",
    },
}
for name, cells in T.items():
    path = root / "notebooks" / name
    nb = json.load(open(path))
    for i, src in cells.items():
        assert nb["cells"][i]["cell_type"] == "markdown", (name, i)
        nb["cells"][i]["source"] = src
    json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
    print(name, len(cells), "cells translated")
