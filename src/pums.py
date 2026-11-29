"""Step 1: weighted PUMS statistics.

Every statistic is weighted (persons: PWGTP); standard errors use the 80 replicate weights.
Denominators: home end = commuters with a departure time (JWDP not missing); work end = all workers
employed in Philadelphia in that industry, including those working from home.
"""
import zipfile

import numpy as np
import pandas as pd

import config

WEIGHTS = ["PWGTP"] + [f"PWGTP{r}" for r in range(1, 81)]

# First two digits of NAICSP → LODES CNS (handoff Appendix A); 3MS = manufacturing n.e.c., 4MS = retail n.e.c. (data dictionary)
NAICS2_CNS = {"11": "01", "21": "02", "22": "03", "23": "04", "31": "05", "32": "05", "33": "05", "3M": "05",
              "42": "06", "44": "07", "45": "07", "4M": "07", "48": "08", "49": "08", "51": "09", "52": "10",
              "53": "11", "54": "12", "55": "13", "56": "14", "61": "15", "62": "16", "71": "17", "72": "18",
              "81": "19", "92": "20"}

# LODES CNS industry names (NAICS sectors)
CNS_NAMES = {"CNS01": "Agriculture, forestry, fishing & hunting", "CNS02": "Mining, quarrying, oil & gas",
             "CNS03": "Utilities", "CNS04": "Construction", "CNS05": "Manufacturing", "CNS06": "Wholesale trade",
             "CNS07": "Retail trade", "CNS08": "Transportation & warehousing", "CNS09": "Information",
             "CNS10": "Finance & insurance", "CNS11": "Real estate & rental", "CNS12": "Professional & technical services",
             "CNS13": "Management of companies", "CNS14": "Administrative & support services",
             "CNS15": "Educational services", "CNS16": "Health care & social assistance",
             "CNS17": "Arts, entertainment & recreation", "CNS18": "Accommodation & food services",
             "CNS19": "Other services", "CNS20": "Public administration"}

# LODES OD industry groups: SI01 goods producing, SI02 trade, transportation and utilities, SI03 all other services
CNS_SI = {**{c: "SI01" for c in ["CNS01", "CNS02", "CNS04", "CNS05"]},
          **{c: "SI02" for c in ["CNS03", "CNS06", "CNS07", "CNS08"]},
          **{f"CNS{i:02d}": "SI03" for i in range(9, 21)}}


def read_pums(kind: str, usecols: list, states: list = config.PUMS_STATES) -> pd.DataFrame:
    """Read the PUMS person (kind="p") or housing (kind="h") CSV; everything is read as strings so codes keep leading zeros."""
    frames = []
    for s in states:
        with zipfile.ZipFile(config.RAW / "pums" / f"csv_{kind}{s}.zip") as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            frames.append(pd.read_csv(z.open(name), usecols=usecols, dtype=str))
    return pd.concat(frames, ignore_index=True)


def naicsp_to_cns(naicsp: pd.Series) -> pd.Series:
    """NAICSP → "CNS01"…"CNS20". Military (92811P*) and 999920 (not worked in the last 5 years) have no industry and return NaN."""
    return ("CNS" + naicsp.str[:2].map(NAICS2_CNS)).where(~naicsp.str.startswith("92811P", na=False))


def time_bands(dictionary: pd.DataFrame, var: str) -> pd.DataFrame:
    """Banded time codes of JWDP/JWAP: code, start and end in minutes after midnight (end exclusive).

    dictionary is the data-dictionary CSV (header=None, names=range(7)); column 4 holds the code and column 6 a label such as "12:00 a.m. to 12:29 a.m.".
    """
    d = dictionary[(dictionary[0] == "VAL") & (dictionary[1] == var) & dictionary[6].str.contains(" to ")]
    t = d[6].str.replace(".", "").str.upper().str.split(" TO ", expand=True)
    start, end = (pd.to_datetime(t[i], format="%I:%M %p") for i in (0, 1))
    return pd.DataFrame({"code": d[4].to_numpy(), "start": (start.dt.hour * 60 + start.dt.minute).to_numpy(),
                         "end": (end.dt.hour * 60 + end.dt.minute + 1).to_numpy()})


def codes_in_window(dictionary: pd.DataFrame, var: str, start: str, end: str) -> list:
    """Codes whose band starts in [start, end). start and end are "HH:MM"; end may be "24:00"."""
    b = time_bands(dictionary, var)
    lo, hi = (int(x[:2]) * 60 + int(x[3:]) for x in (start, end))
    return b.loc[(b.start >= lo) & (b.start < hi), "code"].tolist()


def weighted_mean(df: pd.DataFrame, col: str, mask: pd.Series, weight: str = "PWGTP") -> float:
    """Weighted mean of col within mask."""
    d = df.loc[mask, [col, weight]]
    return float((d[col] * d[weight]).sum() / d[weight].sum())


def weighted_median(df: pd.DataFrame, col: str, mask: pd.Series, weight: str = "PWGTP") -> float:
    """Weighted median of col within mask (missing values ignored)."""
    d = df.loc[mask, [col, weight]].dropna().sort_values(col)
    cum = d[weight].cumsum()
    return float(d[col].iloc[cum.searchsorted(cum.iloc[-1] / 2)])


def weighted_share(df: pd.DataFrame, numer: pd.Series, denom: pd.Series | None = None,
                   weight: str = "PWGTP") -> float:
    """Weighted share: sum(w[numer & denom]) / sum(w[denom]). Uses all rows when denom is None."""
    if denom is None:
        denom = pd.Series(True, index=df.index)
    w = df[weight]
    return w[numer & denom].sum() / w[denom].sum()


def replicate_se(df: pd.DataFrame, stat_fn, n_rep: int = 80) -> float:
    """Standard error from the 80 replicate weights: SE = sqrt(4/80 × Σ(θ_r − θ)²).

    stat_fn(df, weight_col) -> float, e.g.
    lambda d, w: weighted_share(d, night & carless, night, weight=w)
    """
    theta = stat_fn(df, "PWGTP")
    reps = np.array([stat_fn(df, f"PWGTP{r}") for r in range(1, n_rep + 1)])
    return float(np.sqrt(4 / n_rep * ((reps - theta) ** 2).sum()))
