"""Generate notebooks/00_network.ipynb (keeps the original metadata, rewrites all cells). Usage: python write_nb00.py <notebook path>"""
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

# Step 0: walk network and shared base layers

**Purpose:** Night-shift commuters reach night buses on foot, so every later step measures walks to and from night stops. This step
builds the one walk network they all share.

**Method:** We read the OpenStreetMap walk network for Philadelphia plus a 1.6 km buffer, so that commuters near the city line can
reach stops just outside it, keep its largest connected part, and make it undirected, one edge per street segment, so that
streetlights (step 5a) and walking flows (step 5b) attach to segments. The same step saves the city boundary and the tract-to-PUMA
crosswalk that links ACS tracts with PUMS areas.
""")
code("""
import sys
from pathlib import Path

ROOT = Path.cwd().parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

import config
from config import OUT
from src import network
""")
md("""
## 1. Read the walk network

Read the OSM snapshot, keep only the largest connected component, then make it undirected: one edge per street segment,
because step 5a attaches streetlights and step 5b accumulates flows per segment.
Project to EPSG:2272; edge length `length_m` stays in metres. Each edge gets an `edge_id`; all later steps use these node and edge IDs.
""")
code("""
nodes, edges = network.build_walk_network()
boundary = network.city_boundary()
in_city = nodes.within(boundary.geometry.iloc[0])
print(f"{len(nodes):,} nodes ({in_city.mean():.1%} inside the city), {len(edges):,} edges, total length {edges.length_m.sum() / 1000:,.0f} km")
""")
md("""
## 2. Check the network

Acceptance: a single connected component, no isolated nodes, all edge lengths positive, edge lengths in metres.
Then build a pandana network and spot-check that network distances are never shorter than straight-line distances.
""")
code("""
G = nx.from_pandas_edgelist(edges, "u", "v")
assert nx.is_connected(G), "the network has more than one connected component"
assert set(G.nodes) == set(nodes.node_id), "isolated nodes, or edge endpoints missing from the node table"
assert nodes.node_id.is_unique and edges.edge_id.is_unique
assert (edges.length_m > 0).all(), f"{(edges.length_m <= 0).sum()} edges have non-positive length"

# Units: length_m (metres) should be about the projected geometry length (feet) ÷ FT_PER_M
unit_ratio = edges.length_m / (edges.length / config.FT_PER_M)
print("length_m ÷ geometry length (m):")
print(unit_ratio.describe(percentiles=[0.01, 0.5, 0.99]).round(3).to_string())
print("\\nEdge length (m):")
print(edges.length_m.describe(percentiles=[0.01, 0.5, 0.99]).round(1).to_string())
""")
code("""
# pandana: for 1,000 random node pairs, network distance should not be shorter than straight-line distance (1% tolerance)
net = network.to_pandana(nodes, edges)
a, b = nodes.sample(1000, random_state=0), nodes.sample(1000, random_state=1)
d_net = np.array(net.shortest_path_lengths(a.node_id.to_numpy(), b.node_id.to_numpy()))
d_line = np.hypot(a.x.to_numpy() - b.x.to_numpy(), a.y.to_numpy() - b.y.to_numpy()) / config.FT_PER_M
ok = d_line > 0
assert (d_net[ok] >= 0.99 * d_line[ok]).all(), "some network distances are shorter than the straight line"
print(f"Median detour ratio (network ÷ straight-line distance): {np.median(d_net[ok] / d_line[ok]):.2f}")
""")
code("""
# Citywide network overview (for the website)
fig, ax = plt.subplots(figsize=(8, 9))
edges.plot(ax=ax, linewidth=0.1, color="0.3")
boundary.boundary.plot(ax=ax, color="crimson", linewidth=1)
ax.set_axis_off()
ax.set_title("Philadelphia walk network (OSM) and city boundary");
""")
md("""
## 3. Tract → PUMA crosswalk

From the 2020 tract → 2020 PUMA relationship file, for the PUMA-level consistency check in step 2. Each tract belongs to exactly one PUMA.
""")
code("""
rel = pd.read_csv(config.RAW / "boundaries" / "2020_Census_Tract_to_2020_PUMA.txt", dtype=str, encoding="utf-8-sig")
rel = rel[(rel.STATEFP == config.STATE_FIPS) & (rel.COUNTYFP == config.COUNTY_FIPS)]
tract_puma = pd.DataFrame({"tract_geoid": rel.STATEFP + rel.COUNTYFP + rel.TRACTCE, "puma": rel.PUMA5CE})
assert tract_puma.tract_geoid.is_unique
print(f"{len(tract_puma)} tracts, {tract_puma.puma.nunique()} PUMAs")
""")
md("## 4. Save")
code("""
nodes.to_parquet(OUT["00_network"]["nodes"])
edges.to_parquet(OUT["00_network"]["edges"])
boundary.to_parquet(OUT["00_network"]["boundary"])
tract_puma.to_csv(OUT["00_network"]["tract_puma"], index=False)
for f in OUT["00_network"].values():
    print(f.name, f"{f.stat().st_size / 1e6:.1f} MB")
""")

nb["cells"] = cells
nb["metadata"]["kernelspec"] = {"display_name": "night-shift", "language": "python", "name": "python3"}
json.dump(nb, open(path, "w"), ensure_ascii=False, indent=1)
print(len(cells), "cells")
