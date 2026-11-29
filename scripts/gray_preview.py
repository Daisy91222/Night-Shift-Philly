"""Preview figure A (overnight / evening / day) with three candidate day grays."""
import sys
import matplotlib.pyplot as plt
import pandas as pd

dep = pd.read_csv("data/processed/01_departure_time.csv")
dep["group"] = dep.window.where(dep.window.isin(["overnight", "evening"]), "day")
half = dep.assign(slot=dep.start // 30).groupby(["slot", "group"], as_index=False).persons.sum()
grays = {"Mid gray #9b9a96 (current, fails with green)": "#9b9a96", "Light gray #bdbcb7 (recommended)": "#bdbcb7",
         "Dark gray #5f5e5a": "#5f5e5a"}
fig, axes = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
for ax, (title, gray) in zip(axes, grays.items()):
    for g, c in {"overnight": "#eb6834", "evening": "#1baf7a", "day": gray}.items():
        d = half[half.group == g]
        ax.bar(d.slot / 2, d.persons, width=0.5, align="edge", color=c, ec="white", lw=0.5, label=g.capitalize())
    ax.set_ylim(0, 12000)
    ax.set_title(title, loc="left", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].legend(frameon=False, ncol=3, loc="upper right")
axes[-1].set_xticks(range(0, 25, 2), [f"{h}:00" for h in range(0, 25, 2)])
fig.tight_layout()
fig.savefig(sys.argv[1], dpi=110)
