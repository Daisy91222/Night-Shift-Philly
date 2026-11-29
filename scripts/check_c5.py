import pandas as pd, numpy as np
k = pd.read_csv("data/processed/01_profile_night_vs_day.csv").set_index(["variable", "category"])
for g in ["night", "overnight", "evening"]:
    d, se = 100 * k[f"{g}_minus_day"], 100 * k[f"{g}_minus_day_se"]
    sig = d.abs() > 1.645 * se
    big = d.abs() >= 5
    print(g, "| >=5 & sig:", (big & sig).sum(), "| >=5 not sig:", list(d[big & ~sig].round(1).items()), "| sig <5:", (sig & ~big).sum())
