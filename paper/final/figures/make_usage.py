"""Computing time and tokens per day. Run from paper/final: python3 figures/make_usage.py

Reads data/compute-hours.csv and data/token-usage.csv. Needs NumPy and Matplotlib.
"""

import csv
import datetime as dt
import sys
from pathlib import Path

import matplotlib

matplotlib.use("pdf")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "scripts/knowledge_graph"))
from viz_common import AGENTS, AREA_LIGHT, COMPUTE, token_days

INK, SOFT = "#191919", "#666666"
plt.rcParams.update({
    "font.size": 9, "text.color": INK, "axes.labelcolor": INK, "axes.edgecolor": "#999999",
    "xtick.color": SOFT, "ytick.color": SOFT, "axes.titlesize": 9, "axes.titlelocation": "left",
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e6e6e6", "grid.linewidth": 0.6,
    "axes.axisbelow": True, "pdf.fonttype": 42,
})

with (HERE.parent / "data/compute-hours.csv").open(newline="") as file:
    hours = list(csv.DictReader(file))
tokens, undated = token_days(HERE.parent / "data/token-usage.csv")

columns = (
    ("Thousand core-hours", 1e3, [(name, area, [float(row[key]) for row in hours]) for key, name, area in COMPUTE], {}),
    ("Billion tokens", 1e9, [(name, area, [sum(row[name]) for row in tokens]) for name, area in AGENTS],
     {undated["day"]: undated["tokens"]}),
)
figure, panels = plt.subplots(2, 2, figsize=(7.1, 4.0), sharex=True, gridspec_kw={"wspace": 0.16, "hspace": 0.22})
# Separate observations end on different days. Never pad missing hours with zero.
for (unit, scale, series, extra), (top, low), rows in zip(columns, panels.T, (hours, tokens)):
    days = [dt.datetime.fromisoformat(row["day"]) for row in rows]
    base = np.zeros(len(days))
    for name, area, values in series:
        top.bar(days, np.array(values) / scale, 0.86, base, color=AREA_LIGHT[area], label=name)
        base += np.array(values) / scale
    total = np.cumsum(base + [extra.get(row["day"], 0) / scale for row in rows])
    low.plot(days, total, color=INK, lw=1.6)
    low.annotate(f"{total[-1]:.1f}" + ("" if extra else "  "), (days[-1], total[-1]), (0, -24 if extra else 0), textcoords="offset points",
                 ha="right", va="center")
    low.set_ylim(0)
    top.set_title(f"{unit} per day")
    low.set_title(f"{unit}, total")
    top.legend(loc="upper left", reverse=True, fontsize=8)
    low.xaxis.set_major_locator(mdates.DayLocator(bymonthday=(3, 18)))
    low.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    print(unit, total[-1])
figure.savefig(HERE / "v13_usage.pdf", bbox_inches="tight", pad_inches=0.03)
