# Who Keeps Philadelphia Running After Dark?

Transit access and vulnerability of Philadelphia's night-shift commuters, and how cuts to Owl service affect efficiency and safety. MUSA 5500 final project.

**Website:** https://Daisy91222.github.io/Night-Shift-Philly/

Design details and decisions are in the project's engineering log. This README only explains how the code is organized and the order to run it in.

## Run order

| Notebook | Step | Reads | Writes (`data/processed/`) |
| --- | --- | --- | --- |
| `00_network` | Walk network, boundary, tract → PUMA | OSM | `00_*` |
| `01_profile` | PUMS commuter profile and citywide parameters | PUMS | `01_*` (incl. `01_pums_params.json`) |
| `02_place_on_network` | Place home and work ends on network nodes | ACS, block population, LODES, `00_*`, `01_pums_params.json` | `02_*` |
| `03_night_service` | Night stop × route table | GTFS | `03_*` |
| `04_access` | Stop and route choice, coverage, detour | `00_*`, `02_*`, `03_*` | `04_*` |
| `04b_od_connectivity` | OD connectivity check: direct, one transfer or not connected | LODES OD, `01_*`, `02_*`, `03_*`, `04_*` | `04b_*` |
| `05a_lighting` | Effective streetlight density | Streetlights, 311, `00_*`, `03_*` | `05a_*` |
| `05b_corridors` | Commute corridors and safety metrics | `00_*`, `02_*`, `04_*`, `05a_*` | `05b_*` |
| `06_scenarios` | Compare service scenarios: cuts, improvements, cost-saving cuts and reallocation | All of the above | `06_*` |
| `06b_regression` | Who bears the change: car-free, poverty, race, income (tract models and income deciles) | `06_*`, ACS | `06b_*` |
| `06c_sensitivity` | Sensitivity: 5 or 10 candidate stops, full-headway or capped delay (steps 4–6b re-run) | All of the above | `06c_*` |

`00`, `01` and `03` do not depend on each other and can run in parallel; `05a` only needs the network and stops, so it can run before `04`.

## Layout

```
config.py        All parameters and output paths (tune parameters here only)
src/             Reusable computation functions
  fetch.py       Download raw data
  pums.py        Weighted PUMS statistics
  network.py     Walk network; tract → block → node
  gtfs.py        Night stop × route table
  access.py      Step 4: stop and route choice (reused in step 6)
  lighting.py    Step 5a: effective streetlight density
  corridors.py   Step 5b: shortest paths and corridors (reused in step 6)
  scenarios.py   Step 6: modify the stop × route table and re-run
notebooks/       One notebook per step: explains what was done and makes the figures
data/raw/        Raw downloads, read-only; files over 50 MB are not in git
data/processed/  Outputs of each step, the only hand-off point between steps
data/web/        Lightweight files exported for the website and dashboard
dashboard/       Panel dashboard
site/            Website pages, JS and styles (Quarto + MapLibre; plan in site/PLAN.md)
```

## Three conventions

1. **Each notebook reads only files in `data/processed/`** and never relies on variables in another notebook's memory. Any step can be re-run on its own.
2. **The computations for steps 4 and 5b live in `src/`** with the signature "stop × route table in → results out", so every scenario in step 6 calls the same function.
3. **Units:** `EPSG:2272` is in feet. Convert with `config.m_to_ft()` before geometric buffers and spatial joins; network distances are always in metres.

## Environment

```bash
conda env create -f environment.yml
conda activate night-shift
cp .env.example .env   # add your Census API key
jupyter lab
```

Install pandana from conda-forge; pip installs often fail at compile time.
