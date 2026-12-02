"""Project parameters and file paths.

Every notebook and src module reads its parameters from here; tune parameters in this file only.
Values come from the "Time definitions and parameters" section of the engineering log and are initial values.

Unit conventions (important):
- EPSG:2272 is in US survey feet, not metres. Geometric operations in 2272 (buffers, spatial joins)
  must first convert metres to feet with m_to_ft().
- Network distances are always in metres: the OSMnx edge `length` is in metres, and pandana works in metres.
"""
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"              # Raw downloads, read-only
PROCESSED = DATA / "processed"  # Outputs of each step, the only hand-off point between steps
WEB = DATA / "web"              # Lightweight files exported for the website and dashboard (GeoJSON / JSON / CSV)

# ---------------------------------------------------------------------------
# Geography and units
# ---------------------------------------------------------------------------
CRS = "EPSG:2272"   # NAD83 / Pennsylvania South (ftUS)
CRS_WGS84 = "EPSG:4326"
STATE_FIPS = "42"
COUNTY_FIPS = "101"  # Philadelphia County = City of Philadelphia
PLACE_NAME = "Philadelphia, Pennsylvania, USA"
PLACE_GEOID = "4260000"  # TIGER place: City of Philadelphia
PHL_POWPUMA = "03200"  # PUMS works in Philadelphia = POWSP 042 and POWPUMA 03200 (all 11 city PUMAs combined; source: IPUMS crosswalk)

FT_PER_M = 3.280833333  # US survey feet


def m_to_ft(meters: float) -> float:
    """Metres → EPSG:2272 units (US survey feet)."""
    return meters * FT_PER_M


# ---------------------------------------------------------------------------
# Time definitions
# ---------------------------------------------------------------------------
NIGHT_START_S = 0             # 00:00
NIGHT_END_S = 5 * 3600        # 05:00 (exclusive)
NIGHT_WINDOW_MIN = 300        # Numerator of the headway
EVENING_DEPART = ("16:00", "21:00")  # Evening-shift departure window; the return trip falls roughly between midnight and 5 a.m.

# ---------------------------------------------------------------------------
# Data versions
# ---------------------------------------------------------------------------
ACS_YEAR = 2024        # ACS 5-year 2020–2024
PUMS_YEAR = 2024       # PUMS 5-year 2020–2024
BLOCK_POP_YEAR = 2020  # 2020 Census PL 94-171
LODES_YEAR = 2024      # Latest LODES8 year for Pennsylvania (released 2026-10); WAC and OD use the same year
OD_JOB_TYPE = "JT00"   # OD matches WAC: all jobs
PUMS_STATES = ["pa"]   # Pennsylvania residents only; per LODES they hold 86.6% of Philadelphia jobs, the rest are mostly NJ/DE commuters
GTFS_SERVICE_DATE = "20261118"  # Representative weekday (Wednesday): feed valid 20261101–20270220, avoiding Thanksgiving and year-end holidays

# ACS summary-table variables (checked against the Census API variable list)
ACS_VARS = {
    "B08302_001E": "workers_total",       # Time leaving home: total
    "B08302_002E": "depart_0000_0459",    # 12:00–4:59 a.m. (overnight shift)
    "B08302_015E": "depart_1600_2359",    # 4:00–11:59 p.m. (parent band of the evening shift)
    "B08141_001E": "commuters_total",     # By vehicles available: total
    "B08141_002E": "commuters_no_vehicle",  # No vehicle available
    # Supplementary models in step 6b
    "B17001_001E": "pov_universe",        # Poverty status: total
    "B17001_002E": "pov_below",           # Below poverty level
    "B03002_001E": "pop_total",           # Hispanic or Latino origin by race: total
    "B03002_004E": "pop_nh_black",        # Non-Hispanic Black
    "B03002_012E": "pop_hispanic",        # Hispanic or Latino
    "B19013_001E": "median_income",       # Median household income (dollars; negative codes = not available)
}

# ---------------------------------------------------------------------------
# Step 0: walk network
# ---------------------------------------------------------------------------
NETWORK_BUFFER_M = 1600  # Buffer the city boundary by 1.6 km when pulling OSM so nodes near the edge can reach stops outside the city

# ---------------------------------------------------------------------------
# Step 1: profile
# ---------------------------------------------------------------------------
SHRINK_M = 30  # Shrink work-end industry night shares toward the citywide share: p̃ₖ = (nₖ·pₖ + m·p_all) / (nₖ + m)

# ---------------------------------------------------------------------------
# Step 2: placing commuters on the network
# ---------------------------------------------------------------------------
BLOCK_NODE_BUFFER_M = 15

# All 20 LODES WAC industries enter the work end: block value = Σₖ CNSk jobs × p̃ₖ (p̃ₖ from step 1, 01_industry_night_share.csv)
WORK_SECTORS = [f"CNS{i:02d}" for i in range(1, 21)]
WORK_VERSIONS = {  # Work-end weightings; pums is the main one, the others are listed in step 6 tables for reference
    "pums": "PUMS-weighted, all industries (main result)",
    "atus": "Weighted by national ATUS shares (data/raw/atus/atus_night_share.csv)",
    "three_sector": "Original 3 sectors CNS08/16/18, unweighted",
    "pums_no_cns16": "PUMS-weighted, excluding healthcare CNS16",
}

# ---------------------------------------------------------------------------
# Step 3: night service
# ---------------------------------------------------------------------------
OWL_MIN_TRIPS = 3  # A stop × route × direction counts as Owl only with at least 3 weekday trips in 00:00–05:00 (average headway ≤ 100 min)
DEEP_START_S, DEEP_END_S = 1 * 3600, 4 * 3600  # Deep night 01:00–04:00 (exclusive)
OWL_MIN_DEEP_TRIPS = 2  # ...and at least 2 of those trips in the deep night, so a last run just after midnight plus early runs after 4 a.m. do not count
# Headways are computed per stop × route × direction: NIGHT_WINDOW_MIN ÷ that route's trips in the window
DAY_START_S, DAY_END_S = 10 * 3600, 15 * 3600  # Daytime comparison window 10:00–15:00, same 5-hour length as the night window
DAY_MIN_TRIPS = 3  # A day stop has at least 3 trips of one route and direction in the daytime window (mirrors OWL_MIN_TRIPS)

# ---------------------------------------------------------------------------
# Step 4: access
# ---------------------------------------------------------------------------
WALK_SPEED_MPS = 1.3
COVERAGE_RADIUS_M = 800
SEARCH_RADIUS_M = 1600
N_CANDIDATE_STOPS = 3   # Find the 3 nearest stops first, then expand to every route serving them
SCHEDULE_DELAY_FACTOR = 0.5  # Schedule delay = 0.5 × single-route headway (no cap: headways up to 100 min are used as they are)
SCHEDULE_DELAY_CAP = None    # Optional cap on the schedule delay in minutes (None = no cap; step 6c tests 30)
DETOUR_HOTSPOT_RATIO = 1.5  # A node is a detour hotspot when its network walk to the chosen stop is ≥ 1.5 × the straight line
TRANSFER_RADIUS_M = 100  # Step 04b: two night routes are transferable if they share a stop or have stops within 100 m
DETOUR_MIN_EUCLID_M = 100   # Nodes within 100 m straight-line of their stop are left out of the detour ratio (unstable when tiny)

# ---------------------------------------------------------------------------
# Step 5: lighting
# ---------------------------------------------------------------------------
OUTAGE_WINDOW = ("2025-11-01", "2026-10-31")  # 12 months after the LED conversion was completed
OUTAGE_DEDUP_M = 15            # Reports within 15 m with overlapping times are merged into one outage
LIGHT_COUNT_COL = "nlumin"     # Effective density counts luminaires; poles with missing or 0 nlumin count as 0
LAMP_CAP = 2                   # nlumin above 2 is a data error (values such as 138, 320, 3614); capped at 2
OUTAGE_SERVICE_NAMES = ["Street Light Outage"]  # 311 street-light outages only, excluding Alley Light Outage
OUTAGE_DROP_NOTES = ["Service Not Needed"]      # Closed without a real outage
LAMP_BUFFER_M = 20             # A lamp (or outage) counts for every edge within 20 m: lights both sidewalks, skips rear alleys
POORLY_LIT_PER_100M = 1.0      # Poorly lit: fewer than 1 working lamp per 100 m of (edge length + 2 × LAMP_BUFFER_M)
LIGHT_DATA_GAP_HIGHWAY = ["service", "path"]  # Below the threshold these are a lighting data gap (private / park lights), not poorly lit
STOP_LIGHTING_RADIUS_M = 50    # Stop lighting: length-weighted mean density of edges within 50 m; poorly lit below POORLY_LIT_PER_100M
EXPOSED_MIN_POORLY_LIT_M = 50  # Step 5b: a commuter is exposed when the walk to the stop has at least 50 m of poorly lit edges
BLOCK_MERGE_M = 15             # Step 5b street blocks: drive-network intersections within 15 m are merged before cutting blocks
BLOCK_MATCH_M = 30             # A walk edge joins the nearest block within 30 m of its midpoint (reaches the sidewalks of wide streets) ...
BLOCK_MATCH_MAX_DEG = 30       # ... running within 30 degrees of it (so crosswalks, perpendicular to the street, do not join)
PRIORITY_FLOW_TOP = 0.10       # Priority blocks: in the top 10% of walking flow among blocks walked, and poorly lit

# ---------------------------------------------------------------------------
# Step 6: scenarios
# ---------------------------------------------------------------------------
# Route names must match route_short_name in GTFS routes.txt; check after downloading
TOP_FEEDER_ROUTES = ["42", "20", "B1 OWL", "58", "65", "56", "66", "14", "33", "L1 OWL"]  # Step 5b: routes whose feeder blocks carry the most night walkers
SCENARIOS = {
    "baseline": {},
    "headway_x2": {"headway_multiplier": 2},
    "headway_half": {"headway_multiplier": 0.5},  # Reference: every headway halved (twice the night trips)
    "no_b1_owl": {"drop_routes": ["B1 OWL"]},
    "no_l1_owl": {"drop_routes": ["L1 OWL"]},
    "improve_tiers": {"headway_tiers": [(30, 30), (60, 60)]},  # 30/60-min tiers: over 30 and up to 60 min -> 30 min; over 60 min -> 60 min; 30 min or less unchanged
    "improve_cap15": {"headway_cap": 15},                                          # cap 15 min: no night route slower than every 15 min
    "improve_top10": {"headway_multiplier": 0.5, "only_routes": TOP_FEEDER_ROUTES},  # top 10 routes doubled: double service on the 10 busiest feeder routes
}
AFFECTED_DELTA_MIN = 10     # Route cut: the chosen route is removed and access time rises by 10 min or more (or service is lost);
                            # improvement: access time falls by 10 min or more ("benefits")
AFFECTED_RATIO = 1.5        # Doubled headways: new access time at least 1.5 × baseline (headline share; maps use the change in minutes)
SAFETY_DELTA_M = 100        # Safety: poorly lit walk rises by 100 m or more, or the new stop is poorly lit
# Cost-saving scenarios (step 6 section 8). Route lists are derived from the data in the notebook, not fixed here.
TRIM_TARGETS = [0.10, 0.20]  # least-loss cuts: drop the routes with the least access loss per night trip saved until 10% / 20% of night trips are saved
REALLOC_FROM = 0.10          # cuts reallocated: the night trips saved by the 10% least-loss cuts are spent on upgrading the slowest route directions (cost-neutral)
# Step 6c: sensitivity, one parameter changed at a time (config overrides); every other value stays at the baseline
SENS_VARIANTS = {
    "baseline": {},
    "cand_5": {"N_CANDIDATE_STOPS": 5},          # 5 nearest night stops instead of 3
    "cand_10": {"N_CANDIDATE_STOPS": 10},        # 10 nearest night stops
    "delay_1x": {"SCHEDULE_DELAY_FACTOR": 1.0},  # delay = the full headway (riders arrive with no regard to the timetable)
    "delay_cap30": {"SCHEDULE_DELAY_CAP": 30},   # delay at most 30 min (riders time their trip on long-headway routes)
}
SENS_HOTSPOT_TOP = 0.10     # Hotspots: the 10% of tracts with the worst baseline access or the largest change in a scenario
SENS_JACCARD_MIN = 0.6      # Robust: hotspot overlap with the baseline (Jaccard) at least 0.6 and the scenario ranking unchanged
CITY_HALL_LONLAT = (-75.1636, 39.9526)  # Step 6b: distance of each tract to City Hall, to separate income from geography

# ---------------------------------------------------------------------------
# Output file conventions: each step reads only the files the previous steps wrote here
# ---------------------------------------------------------------------------
OUT = {
    "00_network": {
        "nodes": PROCESSED / "00_walk_nodes.parquet",
        "edges": PROCESSED / "00_walk_edges.parquet",
        "boundary": PROCESSED / "00_city_boundary.parquet",
        "tract_puma": PROCESSED / "00_tract_puma_crosswalk.csv",
    },
    "01_profile": {
        "profile": PROCESSED / "01_profile_night_vs_day.csv",
        "params": PROCESSED / "01_pums_params.json",   # Read by step 2
        "industry_share": PROCESSED / "01_industry_night_share.csv",  # Step 2 work-end weights p̃ₖ
        "puma_night": PROCESSED / "01_puma_night_commuters.csv",
        "departure_time": PROCESSED / "01_departure_time.csv",  # Weighted commuters per JWDP band
        "carfree_mode": PROCESSED / "01_carfree_mode.csv",      # How car-free commuters get to work, night vs day
        "commute_time": PROCESSED / "01_commute_time.csv",      # Mean travel time by mode and group
        "si_night_share": PROCESSED / "01_si_night_share.csv",  # Night share by LODES OD industry group SI01–03 (step 04b)
    },
    "02_place": {
        "home_nodes": PROCESSED / "02_home_nodes.parquet",
        "work_nodes": PROCESSED / "02_work_nodes.parquet",
        "tract_bivariate": PROCESSED / "02_tract_bivariate.parquet",
        "consistency": PROCESSED / "02_consistency_check.csv",
        "block_nodes": PROCESSED / "02_block_node_lookup.parquet",
        "work_blocks": PROCESSED / "02_work_blocks.parquet",  # work-end weights per LODES block, all versions (step 04b)
    },
    "03_service": {
        "stop_routes": PROCESSED / "03_owl_stop_routes.parquet",  # stop × route × direction
        "owl_stops": PROCESSED / "03_owl_stops.parquet",
        "day_stops": PROCESSED / "03_day_stops.parquet",
    },
    "04_access": {
        "home": PROCESSED / "04_access_home.parquet",
        "work": PROCESSED / "04_access_work.parquet",
        "coverage": PROCESSED / "04_coverage_day_vs_night.csv",
        "candidates_home": PROCESSED / "04_candidates_home.parquet",  # every candidate stop × route per node, for step 04b
        "candidates_work": PROCESSED / "04_candidates_work.parquet",
    },
    "04b_od": {
        "flows": PROCESSED / "04b_od_flows.parquet",  # night flows by home tract × work block × class
        "tract_connectivity": PROCESSED / "04b_tract_connectivity.parquet",
        "summary": PROCESSED / "04b_summary.csv",
        "route_adj": PROCESSED / "04b_route_adj.csv",
        "outside_city": PROCESSED / "04b_outside_city.csv",
    },
    "05a_lighting": {
        "outages": PROCESSED / "05a_outages_dedup.parquet",
        "edge_lighting": PROCESSED / "05a_edge_lighting.parquet",
        "stop_lighting": PROCESSED / "05a_stop_lighting.parquet",
    },
    "05b_corridors": {
        "edge_flows": PROCESSED / "05b_edge_flows_baseline.parquet",
        "commuter_safety": PROCESSED / "05b_commuter_safety_baseline.parquet",
        "blocks": PROCESSED / "05b_blocks_baseline.parquet",  # street blocks with walking flow and lighting
    },
    "06_scenarios": {
        "results": PROCESSED / "06_scenario_results.parquet",
        "summary": PROCESSED / "06_scenario_summary.csv",
        "tracts": PROCESSED / "06_scenario_tracts.parquet",  # per scenario × end × tract, for step 6b
        "route_rank": PROCESSED / "06_route_rank.csv",  # access loss per night trip saved when each route is dropped
        "cost": PROCESSED / "06_cost_scenarios.csv",    # trips vs access for every scenario
        "specs": PROCESSED / "06_cost_specs.json",      # route lists of the cost-saving scenarios (re-used in step 6c)
    },
    "06b_regression": {
        "or_table": PROCESSED / "06b_or_table.csv",        # every model × quartile: estimate, CI, p, method
        "diagnostics": PROCESSED / "06b_diagnostics.csv",  # Moran's I of residuals, tracts used
        "continuous": PROCESSED / "06b_continuous.csv",    # Spearman correlations and income vs distance R² per scenario
    },
    "06c_sensitivity": {
        "results": PROCESSED / "06c_results.csv",           # per variant × scenario: access, change, affected share, odds ratio
        "hotspots": PROCESSED / "06c_hotspot_overlap.csv",  # per variant × measure: Jaccard and Spearman against the baseline
    },
}
