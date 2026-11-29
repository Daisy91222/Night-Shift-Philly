"""Preview alternatives for figures C and F of notebook 01 (reads data/processed only). Usage: python preview_cf.py <out dir>"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, to_rgba
from matplotlib.ticker import PercentFormatter

out = Path(sys.argv[1])
COLORS = {"night": "#2a78d6", "overnight": "#eb6834", "evening": "#1baf7a", "day": "#bdbcb7"}
LABELS = {"night": "All night shift", "overnight": "Overnight (leave 0:00–4:59)", "evening": "Evening (leave 16:00–20:59)"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "0.92",
                     "axes.axisbelow": True})

k = pd.read_csv("data/processed/01_profile_night_vs_day.csv").set_index(["variable", "category"])
VAR_LABEL = {"vehicles": "Vehicles", "poverty": "Poverty", "mode": "Mode", "industry_group": "Industry", "sex": "Sex",
             "age": "Age", "race": "Race"}
items = [(v, c) for v, keep in [("vehicles", ["none"]), ("poverty", ["below"]), ("mode", None), ("industry_group", None),
                                ("age", None), ("race", None), ("sex", ["female"])]
         for c in (keep or sorted(k.loc[v].index))]
labels = [f"{VAR_LABEL[v]} · {c}" for v, c in items]
groups = ["night", "overnight", "evening"]
diff = pd.DataFrame({g: 100 * k.loc[items, f"{g}_minus_day"].to_numpy() for g in groups})
sig = pd.DataFrame({g: np.abs(k.loc[items, f"{g}_minus_day"].to_numpy()) > 1.645 * k.loc[items, f"{g}_minus_day_se"].to_numpy()
                    for g in groups})
y = np.arange(len(items))[::-1]
breaks = [y[i] - 0.5 for i in np.flatnonzero([a[0] != b[0] for a, b in zip(items[:-1], items[1:])])]

# C option 1: diverging bars, one panel per group; solid = significant, pale = not
fig, axes = plt.subplots(1, 3, figsize=(13, 9.5), sharey=True)
for ax, g in zip(axes, groups):
    big = diff[g].abs() >= 5  # every |difference| >= 5 points is also significant at 90%
    ax.barh(y, diff[g], 0.7, color=[to_rgba(COLORS[g], 1 if b else 0.25) for b in big])
    for yi, d, s in zip(y, diff[g], big):
        if s:
            ax.text(d + (0.4 if d > 0 else -0.4), yi, f"{d:+.0f}", va="center", ha="left" if d > 0 else "right", fontsize=8)
    for b in breaks:
        ax.axhline(b, color="0.85", lw=0.8)
    ax.axvline(0, color="0.3", lw=0.8)
    ax.set_xlim(-17, 17)
    ax.set_title(LABELS[g], color="0.1")
    ax.set_xlabel("vs day (percentage points)")
axes[0].set_yticks(y, labels)
axes[0].set_ylim(-0.6, len(items) - 0.4)
fig.suptitle("How night-shift commuters differ from daytime commuters  ·  solid = 5 points or more (all significant at 90%)",
             y=0.995)
fig.tight_layout()
fig.savefig(out / "C1_diverging_bars.png", dpi=110)

# C option 2: heatmap table; color = difference (blue below day, red above), gray cells = not significant
cmap = LinearSegmentedColormap.from_list("div", ["#2a78d6", "#f0efec", "#e34948"])
fig, ax = plt.subplots(figsize=(7.5, 10))
vals = diff.to_numpy()
ax.imshow(np.where(sig.to_numpy(), vals, np.nan), cmap=cmap, vmin=-15, vmax=15, aspect="auto")
ax.imshow(np.where(sig.to_numpy(), np.nan, 0), cmap=LinearSegmentedColormap.from_list("g", ["#f4f3f0", "#f4f3f0"]),
          aspect="auto")
for i in range(len(items)):
    for j, g in enumerate(groups):
        ax.text(j, i, f"{vals[i, j]:+.1f}", ha="center", va="center", fontsize=9,
                color="0.1" if sig.iloc[i, j] else "0.6")
ax.set_xticks(range(3), ["All night", "Overnight", "Evening"])
ax.xaxis.tick_top()
ax.set_yticks(range(len(items)), labels)
ax.grid(False)
for b in np.flatnonzero([a[0] != b[0] for a, b in zip(items[:-1], items[1:])]):
    ax.axhline(b + 0.5, color="white", lw=3)
ax.spines[:].set_visible(False)
ax.set_title("Night-shift minus daytime share (percentage points)\n"
             "red = higher, blue = lower, gray = not significant", fontsize=10, pad=28)
fig.tight_layout()
fig.savefig(out / "C2_heatmap.png", dpi=110)

# F data
cf = pd.read_csv("data/processed/01_carfree_mode.csv").set_index("mode")

# F option 1: 100% stacked bars; taxi, bike and other folded into "Other"
parts = {"Bus": ["bus"], "Car (ride / borrowed)": ["car"], "Walk": ["walk"], "Rail": ["rail"],
         "Other (taxi, bike, other)": ["taxi", "bike", "other"]}
short = {"Car (ride / borrowed)": "Car", "Other (taxi, bike, other)": "Other"}


def stacked(seg_colors, dark_text, fname, names_inside):
    fig, ax = plt.subplots(figsize=(10, 2.8))
    for yi, g in [(1, "night"), (0, "day")]:
        left = 0
        for (name, modes), c in zip(parts.items(), seg_colors):
            w = cf.loc[modes, g].sum()
            ax.barh(yi, w, 0.6, left=left, color=c, ec="white", lw=1.5, label=name if g == "night" else None)
            if w > 0.06:
                txt = f"{short.get(name, name)}\n{w:.0%}" if names_inside else f"{w:.0%}"
                ax.text(left + w / 2, yi, txt, ha="center", va="center", color="0.1" if c in dark_text else "white",
                        fontsize=9.5, fontweight="bold")
            left += w
    ax.set_yticks([1, 0], ["Night shift", "Day"])
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlim(0, 1)
    ax.grid(False)
    ax.legend(ncol=5, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=9)
    ax.set_title("How commuters without a household vehicle get to work", pad=30)
    fig.tight_layout()
    fig.savefig(out / fname, dpi=110)


# a: original categorical colors (validated adjacent order; neutral gray for Other)
stacked(["#6250d6", "#e87ba4", "#eda100", "#e34948", "#898781"], ["#eda100"], "F1_stacked.png", False)
# b: one gray ramp, dark to light; mode names inside segments carry identity
grays = ["#4a4944", "#6f6e69", "#93928c", "#b6b5af", "#d6d5d0"]
stacked(grays, grays[3:], "F1b_gray.png", True)
# c: bus (the headline mode) in one accent, everything else in the gray ramp
stacked(["#6250d6"] + grays[1:], grays[3:], "F1c_bus_accent.png", True)

# F option 2: grouped horizontal bars with 90% CIs; key values labeled
order = ["bus", "car", "walk", "rail", "taxi", "other", "bike"]
name = {"bus": "Bus", "car": "Car (ride / borrowed)", "walk": "Walk", "rail": "Rail", "taxi": "Taxi", "other": "Other",
        "bike": "Bike"}
yy = np.arange(len(order))[::-1]
fig, ax = plt.subplots(figsize=(8.5, 4.8))
for g, dy in [("night", 0.19), ("day", -0.19)]:
    v, e = 100 * cf.loc[order, g], 1.645 * 100 * cf.loc[order, f"{g}_se"]
    ax.barh(yy + dy, v, 0.36, xerr=e, color=COLORS[g], label="All night shift" if g == "night" else "Day",
            error_kw={"elinewidth": 1, "ecolor": "0.4"})
    for yi, vi, ei, m in zip(yy + dy, v, e, order):
        if m in ["bus", "walk", "rail", "bike"]:
            ax.text(vi + ei + 0.6, yi, f"{vi:.0f}%", va="center", fontsize=9)
ax.set_yticks(yy, [name[m] for m in order])
ax.xaxis.set_major_formatter(PercentFormatter(100, decimals=0))
ax.set_xlabel("Share of car-free commuters in the group")
ax.set_title("How commuters without a household vehicle get to work")
ax.legend(frameon=False, loc="lower right")
fig.tight_layout()
fig.savefig(out / "F2_grouped_bars.png", dpi=110)
print("saved")
