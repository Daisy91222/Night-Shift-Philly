"""Step 3: build the night "stop × route × direction" table from GTFS."""
from pathlib import Path

import pandas as pd

import config


def read_feed(folder: Path) -> dict:
    """The GTFS tables step 3 needs, all as strings; stop_times gains `sec` (seconds since the start of the service day)."""
    feed = {name: pd.read_csv(folder / f"{name}.txt", dtype=str)
            for name in ["calendar", "calendar_dates", "routes", "trips", "stops"]}
    st = pd.read_csv(folder / "stop_times.txt", dtype=str,
                     usecols=["trip_id", "departure_time", "stop_id", "pickup_type"])
    st["sec"] = to_seconds(st.departure_time)
    feed["stop_times"] = st[st.pickup_type.fillna("0") != "1"]  # boardings only
    return feed


def to_seconds(times: pd.Series) -> pd.Series:
    """GTFS times → seconds since the start of the service day. After-midnight times such as '25:30:00' stay above 24 h."""
    hms = times.str.strip().str.split(":", expand=True).astype(int)
    return hms[0] * 3600 + hms[1] * 60 + hms[2]


def active_service_ids(feed: dict, date: str) -> set:
    """service_ids running on date (YYYYMMDD): calendar, plus calendar_dates additions, minus removals."""
    cal, ex = feed["calendar"], feed["calendar_dates"]
    dow = pd.Timestamp(date).day_name().lower()
    on = cal[(cal[dow] == "1") & (cal.start_date <= date) & (cal.end_date >= date)].service_id
    ex = ex[ex.date == date]
    return (set(on) | set(ex.service_id[ex.exception_type == "1"])) - set(ex.service_id[ex.exception_type == "2"])


def window_boardings(feed: dict, date: str, start_s: int, end_s: int) -> pd.DataFrame:
    """Boardings at clock times [start_s, end_s) on date.

    Trips after midnight usually belong to the previous service day and are written as 24:00 or later, so the
    previous day's trips are included at times shifted by 24 h. Adds `clock_s` (seconds after midnight of date).
    """
    prev = (pd.Timestamp(date) - pd.Timedelta(days=1)).strftime("%Y%m%d")
    st, trips = feed["stop_times"], feed["trips"]
    parts = []
    for day, shift in [(date, 0), (prev, 24 * 3600)]:
        t = trips[trips.service_id.isin(active_service_ids(feed, day))]
        e = st[(st.sec >= start_s + shift) & (st.sec < end_s + shift)].merge(t, on="trip_id")
        parts.append(e.assign(clock_s=e.sec - shift))
    routes = feed["routes"][["route_id", "route_short_name", "route_type"]]
    return pd.concat(parts, ignore_index=True).merge(routes, on="route_id")


def stop_route_trips(boardings: pd.DataFrame, window_min: float = config.NIGHT_WINDOW_MIN,
                     deep: tuple = (config.DEEP_START_S, config.DEEP_END_S)) -> pd.DataFrame:
    """One row per stop × route × direction: n_trips in the window, n_deep in the deep-night part, and
    headway_min = window_min ÷ n_trips. Other routes at the same stop are not combined."""
    keys = ["stop_id", "route_id", "route_short_name", "route_type", "direction_id"]
    is_deep = boardings.clock_s.between(deep[0], deep[1] - 1)
    out = pd.DataFrame({"n_trips": boardings.groupby(keys).trip_id.nunique(),
                        "n_deep": boardings[is_deep].groupby(keys).trip_id.nunique()}).fillna({"n_deep": 0})
    out = out.astype({"n_deep": int}).reset_index()
    return out.assign(headway_min=window_min / out.n_trips)
