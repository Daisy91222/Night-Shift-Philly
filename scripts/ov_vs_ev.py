"""Overnight minus evening differences (replicate-weight SEs) for every profile category."""
import numpy as np
import pandas as pd
import config
from src import pums

dd = pd.read_csv(config.RAW / "pums" / f"PUMS_Data_Dictionary_{config.PUMS_YEAR - 4}-{config.PUMS_YEAR}.csv", header=None, names=range(7), dtype=str)
pcols = ["SERIALNO", "PUMA", "JWDP", "JWTRNS", "NAICSP", "AGEP", "SEX", "RAC1P", "HISP", "POVPIP", "ADJINC"] + pums.WEIGHTS
p = pums.read_pums("p", pcols).merge(pums.read_pums("h", ["SERIALNO", "VEH", "HINCP"]), on="SERIALNO", how="left")
num = pums.WEIGHTS + ["AGEP", "POVPIP", "ADJINC", "VEH", "HINCP"]
p[num] = p[num].apply(pd.to_numeric)
p["hh_income"] = p.HINCP * p.ADJINC / 1e6
p["CNS"] = pums.naicsp_to_cns(p.NAICSP)
rel = pd.read_csv(config.RAW / "boundaries" / "2020_Census_Tract_to_2020_PUMA.txt", dtype=str, encoding="utf-8-sig")
com = p[p.PUMA.isin(rel.loc[(rel.STATEFP == "42") & (rel.COUNTYFP == "101"), "PUMA5CE"]) & p.JWDP.notna()].copy()
ov = com.JWDP.isin(pums.codes_in_window(dd, "JWDP", "00:00", "05:00"))
ev = com.JWDP.isin(pums.codes_in_window(dd, "JWDP", "16:00", "21:00"))
mode = {"01": "car", "08": "car", "02": "bus", "03": "rail", "04": "rail", "05": "rail", "06": "rail", "07": "taxi", "09": "bike", "10": "walk", "12": "other"}
IND8 = {"CNS16": "Health care", "CNS08": "Transport & warehousing", "CNS18": "Accommodation & food", "CNS07": "Retail", "CNS05": "Manufacturing", "CNS15": "Education", "CNS12": "Prof & admin", "CNS13": "Prof & admin", "CNS14": "Prof & admin"}
race = np.select([com.HISP != "01", com.RAC1P == "1", com.RAC1P == "2", com.RAC1P == "6"], ["Hispanic", "NH White", "NH Black", "NH Asian"], "NH other")
cats = {"vehicles": com.VEH.eq(0).map({True: "none", False: "1+"}).where(com.VEH.notna()),
        "poverty": com.POVPIP.lt(100).map({True: "below", False: "above"}).where(com.POVPIP.notna()),
        "mode": com.JWTRNS.map(mode), "industry_group": com.CNS.map(IND8).fillna("Other").where(com.CNS.notna()),
        "industry": com.CNS, "sex": com.SEX.map({"1": "male", "2": "female"}),
        "age": pd.cut(com.AGEP, [15, 24, 44, 64, 120], labels=["16-24", "25-44", "45-64", "65+"]), "race": pd.Series(race, index=com.index)}
rows = []
f = lambda d, w: pums.weighted_median(d, "hh_income", ov, weight=w) - pums.weighted_median(d, "hh_income", ev, weight=w)
rows.append(("income", "median", f(com, "PWGTP"), pums.replicate_se(com, f)))
for var, s in cats.items():
    for cat in sorted(s.dropna().unique()):
        f = lambda d, w: pums.weighted_share(d, s == cat, ov & s.notna(), weight=w) - pums.weighted_share(d, s == cat, ev & s.notna(), weight=w)
        rows.append((var, cat, 100 * f(com, "PWGTP"), 100 * pums.replicate_se(com, f)))
r = pd.DataFrame(rows, columns=["variable", "category", "ov_minus_ev", "se"])
r["z"] = r.ov_minus_ev / r.se
r["sig"] = np.select([r.z.abs() > 2.576, r.z.abs() > 1.96, r.z.abs() > 1.645], ["***", "**", "*"], "")
pd.set_option("display.width", 200)
print(r.round(1).to_string(index=False))
