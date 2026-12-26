"""Draw tokens per day and in total: python3 plot_tokens.py token_usage.csv OUT_DIR"""
import datetime as dt
import sys

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from viz_common import AGENTS, AREA_LIGHT, LIGHT, setup_fonts, token_days

setup_fonts()
rows, undated = token_days(sys.argv[1])
days = [dt.datetime.fromisoformat(row["day"]) for row in rows]
total = {agent: np.array([sum(row[agent]) for row in rows]) for agent, _ in AGENTS}
written = {agent: np.array([row[agent][2] for row in rows]) for agent, _ in AGENTS}
running = np.cumsum(sum(total.values()) + [undated["tokens"] * (row["day"] == undated["day"]) for row in rows])

fig, axes = plt.subplots(
    3, 1, figsize=(12, 8.6), sharex=True, height_ratios=(3, 2, 2), layout="constrained", facecolor=LIGHT["surface"]
)
for axis, values, scale in ((axes[0], total, 1e6), (axes[1], written, 1e6)):
    base = np.zeros(len(days))
    for agent, area in AGENTS:
        axis.bar(days, values[agent] / scale, 0.84, base, color=AREA_LIGHT[area], edgecolor=LIGHT["surface"],
                 linewidth=0.8, label=agent)
        base += values[agent] / scale
axes[0].legend(frameon=False, loc="upper left", reverse=True, fontsize=11)
axes[2].plot(days, running / 1e9, color=LIGHT["ink"], linewidth=2)
axes[2].annotate(f"{running[-1] / 1e9:.2f} billion", (days[-1], running[-1] / 1e9), (0, -20),
                 textcoords="offset points", ha="right", va="center", fontsize=12, fontweight="bold")
titles = ("Tokens processed per day (million)", "Of these, written by the models (million)",
          "Total since 3 November (billion)")
for axis, title in zip(axes, titles):
    axis.set_title(title, loc="left", fontsize=13)
    axis.set_ylim(0)
    axis.grid(axis="y", color=LIGHT["grid"])
    axis.set_axisbelow(True)
    axis.spines[["top", "right", "left"]].set_visible(False)
    axis.spines["bottom"].set_color(LIGHT["axis"])
    axis.tick_params(colors=LIGHT["ink2"], length=0)
    axis.yaxis.set_major_formatter(lambda value, _: f"{value:,.4g}")
axes[2].xaxis.set_major_locator(mdates.WeekdayLocator(mdates.TU))
axes[2].xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
axes[2].set_xlim(days[0] - dt.timedelta(hours=14), days[-1] + dt.timedelta(hours=14))
fig.savefig(f"{sys.argv[2]}/token_usage.png", dpi=150)
print({agent: int(values.sum()) for agent, values in total.items()}, undated, int(running[-1]))
