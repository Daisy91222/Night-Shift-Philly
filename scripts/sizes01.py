import pandas as pd
import config
from src import pums
dd = pd.read_csv(config.RAW / "pums" / f"PUMS_Data_Dictionary_{config.PUMS_YEAR - 4}-{config.PUMS_YEAR}.csv", header=None, names=range(7), dtype=str)
p = pums.read_pums("p", ["SERIALNO", "PUMA", "JWDP", "JWTRNS", "JWMNP", "PWGTP"]).merge(pums.read_pums("h", ["SERIALNO", "VEH"]), on="SERIALNO", how="left")
rel = pd.read_csv(config.RAW / "boundaries" / "2020_Census_Tract_to_2020_PUMA.txt", dtype=str, encoding="utf-8-sig")
com = p[p.PUMA.isin(rel.loc[(rel.STATEFP == "42") & (rel.COUNTYFP == "101"), "PUMA5CE"]) & p.JWDP.notna()].copy()
com["PWGTP"] = com.PWGTP.astype(int)
nd, ed = pums.codes_in_window(dd, "JWDP", "00:00", "05:00"), pums.codes_in_window(dd, "JWDP", "16:00", "21:00")
com["g"] = "day"; com.loc[com.JWDP.isin(nd), "g"] = "overnight"; com.loc[com.JWDP.isin(ed), "g"] = "evening"
com["bus"] = com.JWTRNS == "02"; com["carfree"] = com.VEH == "0"
print("JWDP codes:", dd[(dd[0] == "VAL") & (dd[1] == "JWDP")].shape[0], " JWMNP missing among commuters:", com.JWMNP.isna().sum())
print(com.groupby("g").agg(records=("g", "size"), weighted=("PWGTP", "sum"), bus=("bus", "sum"), carfree=("carfree", "sum")))
print("carfree & bus by group:\n", com[com.carfree & com.bus].groupby("g").size())
print(dd[(dd[0] == "VAL") & (dd[1] == "JWDP")].iloc[[0, 1, 2, 50, 100, -2, -1], [4, 6]].to_string())
