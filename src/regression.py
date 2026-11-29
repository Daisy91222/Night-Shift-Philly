"""Step 6b: does the cost (or benefit) of a scenario fall disproportionately on tracts that depend more on transit?

Unit: census tract (home end). Written as functions so step 6c can re-run them with other thresholds.
"""
import json

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.tools.sm_exceptions import PerfectSeparationError, PerfectSeparationWarning

import config


def acs_tracts(path=config.RAW / "acs" / "acs5_2024_tracts.json") -> pd.DataFrame:
    """Tract measures from ACS: shares car_free (no vehicle among commuters), poverty, black (non-Hispanic Black), hispanic;
    income_k (median household income, thousand dollars)."""
    rows = json.load(open(path))
    a = pd.DataFrame(rows[1:], columns=rows[0])
    num = [c for c in config.ACS_VARS if c in a]
    a[num] = a[num].apply(pd.to_numeric, errors="coerce")
    a["tract_geoid"] = a.state + a.county + a.tract
    v = a.rename(columns=config.ACS_VARS)
    return pd.DataFrame({"tract_geoid": v.tract_geoid,
                         "car_free": v.commuters_no_vehicle / v.commuters_total,
                         "poverty": v.pov_below / v.pov_universe,
                         "black": v.pop_nh_black / v.pop_total,
                         "hispanic": v.pop_hispanic / v.pop_total,
                         "income_k": v.median_income.where(v.median_income > 0) / 1000}).replace([np.inf, -np.inf], np.nan)


def quartile(x: pd.Series) -> pd.Series:
    """Quartile 1 (lowest) to 4 (highest); NaN where x is missing."""
    return pd.qcut(x, 4, labels=[1, 2, 3, 4]).astype(float)


def run_regression(tr: pd.DataFrame, outcome: str, group: str, kind: str) -> pd.DataFrame:
    """Compare quartiles 2–4 of `group` with quartile 1.

    kind = "binomial": grouped binomial GLM (logit) of outcome (a share) with var_weights = n; estimates are odds ratios.
    kind = "linear": weighted least squares of outcome (minutes) with weights = n; estimates are differences in minutes.
    Falls back to a descriptive risk ratio (quartile mean ÷ quartile 1 mean) when the GLM fails (e.g. complete separation).
    Returns one row per quartile: estimate, ci_low, ci_high, p, method; the fitted model is in .attrs["model"].
    """
    d = tr.dropna(subset=[outcome, group, "n"])
    f = f"{outcome} ~ C({group}, Treatment(1))"
    try:
        if kind == "binomial":
            m = smf.glm(f, data=d, family=sm.families.Binomial(), var_weights=d.n).fit()
            est, ci, method = np.exp(m.params), np.exp(m.conf_int()), "odds ratio (binomial GLM)"
        else:
            m = smf.wls(f, data=d, weights=d.n).fit()
            est, ci, method = m.params, m.conf_int(), "difference in minutes (WLS)"
        out = pd.DataFrame({"estimate": est, "ci_low": ci[0], "ci_high": ci[1], "p": m.pvalues}).iloc[1:]
        out.index = [int(float(i.split("T.")[1].rstrip("]"))) for i in out.index]
        out = out.assign(method=method)
        out.attrs["model"] = m
    except (np.linalg.LinAlgError, PerfectSeparationError, PerfectSeparationWarning):
        q = d.groupby(group).apply(lambda x: (x[outcome] * x.n).sum() / x.n.sum())
        out = pd.DataFrame({"estimate": q / q.loc[1], "ci_low": np.nan, "ci_high": np.nan, "p": np.nan}).iloc[1:]
        out = out.assign(method="risk ratio (descriptive fallback)")
    return out.rename_axis("quartile").reset_index()
