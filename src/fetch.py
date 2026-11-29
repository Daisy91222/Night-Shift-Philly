"""Data download. Each function writes raw data unchanged to data/raw/<source>/ and skips files that already exist; cleaning happens in the step notebooks.

Only ACS needs a Census API key: copy .env.example to .env and fill in CENSUS_API_KEY.
Run everything from the repository root: `python -m src.fetch`.
"""
import json
import os
import zipfile
from pathlib import Path

import requests
from dotenv import load_dotenv

import config

load_dotenv(config.ROOT / ".env")

CENSUS_API = "https://api.census.gov/data"
TIGER = "https://www2.census.gov/geo/tiger/TIGER2024"
TRACT_PUMA = "https://www2.census.gov/geo/docs/maps-data/data/rel2020/2020_Census_Tract_to_2020_PUMA.txt"
TIGERWEB_BLOCKS = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Tracts_Blocks/MapServer/12"
PUMS_FTP = "https://www2.census.gov/programs-surveys/acs/data/pums"
PUMS_DICT = "https://www2.census.gov/programs-surveys/acs/tech_docs/pums/data_dict"
LODES = "https://lehd.ces.census.gov/data/lodes/LODES8/pa"
GTFS_URL = "https://github.com/septadev/GTFS/releases/latest/download/gtfs_public.zip"
POLES_URL = "https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/Street_Poles/FeatureServer/0"
CARTO_URL = "https://phl.carto.com/api/v2/sql"
NEIGHBORHOODS_URL = ("https://raw.githubusercontent.com/opendataphilly/open-geo-data/master/"
                     "philadelphia-neighborhoods/philadelphia-neighborhoods.geojson")


def census_key() -> str:
    key = os.environ.get("CENSUS_API_KEY")
    if not key:
        raise RuntimeError("Missing CENSUS_API_KEY: set it in .env or export it as an environment variable")
    return key


def _download(url: str, path: Path, **params) -> Path:
    """Download url to path; skip if the file already exists."""
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    r = requests.get(url, params=params or None, timeout=600)
    r.raise_for_status()
    path.write_bytes(r.content)
    return path


def fetch_tiger(out_dir: Path = config.RAW / "boundaries"):
    """Pennsylvania tracts, PUMAs and places (city boundary) from TIGER/Line 2024, plus the 2020 tract → PUMA relationship file."""
    st = config.STATE_FIPS
    urls = [f"{TIGER}/TRACT/tl_2024_{st}_tract.zip", f"{TIGER}/PUMA20/tl_2024_{st}_puma20.zip",
            f"{TIGER}/PLACE/tl_2024_{st}_place.zip", TRACT_PUMA]
    return [_download(u, out_dir / u.rsplit("/", 1)[1]) for u in urls]


def fetch_block_population(out_dir: Path = config.RAW / "census_blocks"):
    """Philadelphia 2020 block boundaries and population (TIGERweb; POP100 = 2020 Census population)."""
    return _download(f"{TIGERWEB_BLOCKS}/query", out_dir / "blocks2020_phl.geojson",
                     where=f"STATE='{config.STATE_FIPS}' AND COUNTY='{config.COUNTY_FIPS}'",
                     outFields="*", outSR=4326, f="geojson")


def fetch_acs_tracts(out_dir: Path = config.RAW / "acs"):
    """ACS 5-year estimates for Philadelphia tracts: estimates and MOEs of config.ACS_VARS (needs an API key)."""
    est = list(config.ACS_VARS)
    cols = ["NAME"] + est + [v[:-1] + "M" for v in est]
    return _download(f"{CENSUS_API}/{config.ACS_YEAR}/acs/acs5", out_dir / f"acs5_{config.ACS_YEAR}_tracts.json",
                     get=",".join(cols), key=census_key(),
                     **{"for": "tract:*", "in": f"state:{config.STATE_FIPS} county:{config.COUNTY_FIPS}"})


def fetch_pums(out_dir: Path = config.RAW / "pums"):
    """PUMS 5-year person (p) and housing (h) CSVs, two zips per state (states in config.PUMS_STATES), plus the data dictionary."""
    names = [f"csv_{t}{s}.zip" for s in config.PUMS_STATES for t in "ph"]
    dict_name = f"PUMS_Data_Dictionary_{config.PUMS_YEAR - 4}-{config.PUMS_YEAR}.csv"
    return ([_download(f"{PUMS_FTP}/{config.PUMS_YEAR}/5-Year/{n}", out_dir / n) for n in names]
            + [_download(f"{PUMS_DICT}/{dict_name}", out_dir / dict_name)])


def fetch_lodes_wac(year: int = config.LODES_YEAR, out_dir: Path = config.RAW / "lodes"):
    """LODES WAC (Pennsylvania, S000, JT00)."""
    name = f"pa_wac_S000_JT00_{year}.csv.gz"
    return _download(f"{LODES}/wac/{name}", out_dir / name)


def fetch_lodes_od(year: int = config.LODES_YEAR, out_dir: Path = config.RAW / "lodes"):
    """LODES OD main (home and work both in Pennsylvania), job type config.OD_JOB_TYPE."""
    name = f"pa_od_main_{config.OD_JOB_TYPE}_{year}.csv.gz"
    return _download(f"{LODES}/od/{name}", out_dir / name)


def fetch_osm(out_dir: Path = config.RAW / "osm"):
    """OSM walk-network snapshot: the walk network within the city boundary buffered by config.NETWORK_BUFFER_M, all components kept, saved as GraphML.

    The largest component and projection are handled in step 00. Needs the night-shift environment (osmnx).
    """
    import osmnx as ox
    from src.network import city_boundary
    path = out_dir / "philly_walk.graphml"
    if not path.exists():
        area = city_boundary().buffer(config.m_to_ft(config.NETWORK_BUFFER_M)).to_crs(config.CRS_WGS84).iloc[0]
        out_dir.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(ox.graph_from_polygon(area, network_type="walk", retain_all=True), path)
    return path


def fetch_osm_drive(out_dir: Path = config.RAW / "osm"):
    """OSM drive-network snapshot over the same area as fetch_osm; used in step 5b to define street blocks (one block = one street
    between two intersections)."""
    import osmnx as ox
    from src.network import city_boundary
    path = out_dir / "philly_drive.graphml"
    if not path.exists():
        area = city_boundary().buffer(config.m_to_ft(config.NETWORK_BUFFER_M)).to_crs(config.CRS_WGS84).iloc[0]
        out_dir.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(ox.graph_from_polygon(area, network_type="drive", retain_all=True), path)
    return path


def fetch_gtfs(out_dir: Path = config.RAW / "gtfs"):
    """SEPTA GTFS: save gtfs_public.zip unchanged and extract its bus feed to out_dir/google_bus/."""
    path = _download(GTFS_URL, out_dir / "gtfs_public.zip")
    with zipfile.ZipFile(path) as z:
        z.extract("google_bus.zip", out_dir)
    zipfile.ZipFile(out_dir / "google_bus.zip").extractall(out_dir / "google_bus")
    return out_dir / "google_bus"


def fetch_streetlights(out_dir: Path = config.RAW / "streetlights"):
    """All OpenDataPhilly Street_Poles (incl. type and nlumin), paged and saved as one GeoJSON."""
    path = out_dir / "street_poles.geojson"
    if path.exists():
        return path
    feats, offset = [], 0
    while True:
        r = requests.get(f"{POLES_URL}/query", timeout=120, params={
            "where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson",
            "orderByFields": "objectid", "resultOffset": offset, "resultRecordCount": 2000})
        r.raise_for_status()
        page = r.json()["features"]
        feats += page
        if len(page) < 2000:
            break
        offset += 2000
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    return path


def fetch_311_outages(out_dir: Path = config.RAW / "outages_311"):
    """311 cases: every service_name containing "light", requested within config.OUTAGE_WINDOW; categories are filtered in the notebook."""
    start, end = config.OUTAGE_WINDOW
    q = (f"SELECT * FROM public_cases_fc WHERE service_name ILIKE '%light%' "
         f"AND requested_datetime >= '{start}' AND requested_datetime < date '{end}' + 1")
    return _download(CARTO_URL, out_dir / f"311_light_{start}_{end}.csv", q=q, format="csv")


def fetch_neighborhoods(out_dir: Path = config.RAW / "neighborhoods"):
    """OpenDataPhilly neighborhood boundaries (used only to name places in figures)."""
    return _download(NEIGHBORHOODS_URL, out_dir / "philadelphia-neighborhoods.geojson")


if __name__ == "__main__":
    for fn in [fetch_tiger, fetch_block_population, fetch_lodes_wac, fetch_lodes_od, fetch_osm, fetch_osm_drive, fetch_gtfs,
               fetch_streetlights, fetch_311_outages, fetch_pums, fetch_acs_tracts, fetch_neighborhoods]:
        print(fn.__name__, "->", fn())
