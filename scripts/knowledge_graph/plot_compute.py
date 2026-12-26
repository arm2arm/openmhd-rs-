"""Draw core-hours per day and in total: python3 plot_compute.py compute_hours.csv OUT_DIR"""
import csv
import datetime as dt
import sys

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from viz_common import AREA_LIGHT, COMPUTE, LIGHT, setup_fonts

setup_fonts()
with open(sys.argv[1], newline="") as file:
    rows = list(csv.DictReader(file))
days = [dt.datetime.fromisoformat(row["day"]) for row in rows]
hours = {key: np.array([float(row[key]) for row in rows]) for key, _, _ in COMPUTE}
total = sum(hours.values())

fig, (top, low) = plt.subplots(
    2, 1, figsize=(12, 7.2), sharex=True, height_ratios=(3, 2), layout="constrained", facecolor=LIGHT["surface"]
)
base = np.zeros(len(days))
for key, name, area in COMPUTE:
    top.bar(days, hours[key], 0.84, base, color=AREA_LIGHT[area], edgecolor=LIGHT["surface"], linewidth=0.8, label=name)
    base += hours[key]
top.set_title("Core-hours per day", loc="left", fontsize=13)
top.legend(frameon=False, loc="upper left", reverse=True, fontsize=11)
low.plot(days, np.cumsum(total) / 1000, color=LIGHT["ink"], linewidth=2)
low.annotate(
    f"{total.sum() / 1000:.1f} thousand", (days[-1], total.sum() / 1000), (-24, 0), textcoords="offset points",
    ha="right", va="center", fontsize=12, fontweight="bold",
)
low.set_title("Total since 3 November (thousand core-hours)", loc="left", fontsize=13)
for axis in (top, low):
    axis.set_ylim(0)
    axis.grid(axis="y", color=LIGHT["grid"])
    axis.set_axisbelow(True)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color(LIGHT["axis"])
    axis.tick_params(colors=LIGHT["ink2"], length=0)
    axis.yaxis.set_major_formatter(lambda value, _: f"{value:,.0f}")
low.xaxis.set_major_locator(mdates.WeekdayLocator(mdates.TU))
low.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
low.set_xlim(days[0] - dt.timedelta(hours=14), days[-1] + dt.timedelta(hours=14))
fig.savefig(f"{sys.argv[2]}/compute_hours.png", dpi=150)
print({key: round(values.sum()) for key, values in hours.items()}, round(total.sum()))
