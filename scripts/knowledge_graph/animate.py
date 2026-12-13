"""Animation of the knowledge graph and the code growing, one frame per 6-hour step.

Usage: python3 animate.py data.json FRAME_DIR
"""
import collections
import datetime as dt
import os
import sys

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np

from graph_draw import draw_graph
from viz_common import loc_ticks
from viz_common import AREA_LIGHT, CODE_AREA, CODE_ORDER, LIGHT, TZ, code_series, events, layout, load, parse_t, setup_fonts, time_range

data = load(sys.argv[1])
fdir = sys.argv[2]
os.makedirs(fdir, exist_ok=True)
setup_fonts()
th = LIGHT
INK, INK2, GRID, AXIS, SURF = th["ink"], th["ink2"], th["grid"], th["axis"], th["surface"]
pos, sectors, S, smax = layout(data)
works = {w["id"]: w for w in data["works"]}
series = sorted(data["series"], key=lambda s: s["t"])
ts = [parse_t(s["t"]) for s in series]
first = {wid: parse_t(t) for wid, t in data["first_seen"].items()}
commit_times = sorted(c["at"] for c in data["commits"] + data["merges"])
X0, X1 = time_range(data)
EVENTS = [(e["time"], e["kind"], e["label"]) for e in events()]
vals = np.array([[code_series(s)[c] for s in series] for c in CODE_ORDER], dtype=float)
cum = np.cumsum(vals, axis=0)
ticks = loc_ticks(cum)

HOLD = 26  # extra frames on the final state
frames = list(range(len(series))) + [len(series) - 1] * HOLD
prev_vis = set()
for fi, k in enumerate(frames):
    s = series[k]
    t = ts[k]
    vis = {w for w in works if first.get(w) and first[w] <= t}
    if k + 1 == len(series):
        vis = set(works)
    new = vis - prev_vis if fi < len(series) else set()
    alpha = {w: (0.45 if w in new else 1.0) for w in vis}
    strength = {w: max(s["strength"].get(w, 0), 1) for w in vis}
    loc = int(sum(code_series(s).values()))

    fig = plt.figure(figsize=(12.8, 7.2), dpi=100, facecolor=SURF)
    ax = fig.add_axes([0.0, 0.0, 0.56, 1.0])
    ax.set_xlim(-1.32, 1.32)
    ax.set_ylim(-1.30, 1.24)
    ax.set_aspect("equal")
    ax.axis("off")
    draw_graph(ax, data, pos, sectors, S, smax, th, visible=vis, alpha=alpha, strength=strength,
               code_label=f"{loc:,} lines", label_scale=0.70, show_named_labels=True, bold_top=0,
               sector_labels=False, wedge_alpha=0.06, highlight=new, primary_note="the method being implemented")

    # ---- right panel
    fig.text(0.585, 0.935, "OpenMHD-RS, as it was built", fontsize=17, fontweight="bold", color=INK, va="top")
    fig.text(0.585, 0.885, "Works cited in the repository join the graph when they first appear",
             fontsize=10, color=INK2, va="top")
    fig.text(0.585, 0.80, t.strftime("%-d %B %Y, %H:%M"), fontsize=21, fontweight="bold", color=INK, va="top")
    n_commits = sum(1 for c in commit_times if c <= t.timestamp())
    n_works = len(vis)
    for i, (lab, val) in enumerate([("lines of Rust", f"{loc:,}"), ("commits", f"{n_commits:,}"),
                                    ("works in the graph", f"{n_works}")]):
        x = 0.585 + i * 0.135
        fig.text(x, 0.705, val, fontsize=19, fontweight="bold", color=INK, va="top")
        fig.text(x, 0.645, lab, fontsize=9.5, color=INK2, va="top")
    # mini code-growth chart
    axm = fig.add_axes([0.60, 0.215, 0.37, 0.27])
    m = k + 1
    zero = np.zeros(m)
    for i, c in enumerate(CODE_ORDER):
        lo = cum[i - 1][:m] if i else zero
        col = AREA_LIGHT[CODE_AREA[c]]
        axm.fill_between(ts[:m], lo, cum[i][:m], color=col, alpha=0.30, lw=0, step="post")
        axm.step(ts[:m], cum[i][:m], where="post", color=col, lw=1.4)
    axm.set_xlim(X0, X1)
    axm.set_ylim(0, 1.03 * ticks[-1])
    axm.set_yticks(ticks)
    axm.set_yticklabels(["0"] + [f"{n // 1000}k" for n in ticks[1:]])
    axm.xaxis.set_major_locator(mdates.DayLocator(interval=7, tz=TZ))
    axm.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b", tz=TZ))
    for sp in ("top", "right", "left"):
        axm.spines[sp].set_visible(False)
    axm.spines["bottom"].set_color(AXIS)
    axm.tick_params(colors=INK2, labelsize=8.5, length=0)
    axm.grid(axis="y", color=GRID, lw=0.7)
    axm.set_axisbelow(True)
    axm.axvline(t, color=INK2, lw=1.0)
    for et, kind, _ in EVENTS:
        if et <= t:
            axm.scatter([et], [ticks[-1]], marker="*" if kind == "accept" else ("D" if kind == "goal" else "o"),
                        s=60 if kind == "accept" else 22, facecolor=INK if kind != "goal" else SURF,
                        edgecolor=INK if kind == "goal" else SURF, linewidths=1.0, zorder=5, clip_on=False)
    fig.text(0.60, 0.515, "Lines of Rust by subsystem", fontsize=10, fontweight="bold", color=INK, va="bottom")
    # colour key under the chart
    for i, c in enumerate(CODE_ORDER):
        x = 0.60 + (i % 3) * 0.125
        y = 0.135 - (i // 3) * 0.035
        fig.patches.append(plt.Circle((x + 0.004, y + 0.006), 0.0045, transform=fig.transFigure, facecolor=AREA_LIGHT[CODE_AREA[c]],
                                      edgecolor="none"))
        fig.text(x + 0.013, y, c, fontsize=8.3, color=INK, va="bottom")
    # latest milestone
    past = [e for e in EVENTS if e[0] <= t]
    if past:
        et, kind, label = past[-1]
        fig.text(0.585, 0.600, "Latest milestone", fontsize=9, color=INK2, va="top")
        fig.text(0.585, 0.570, f"{et:%-d %b}  \u2013  {label}", fontsize=11, color=INK,
                 fontweight="bold" if kind == "accept" else "normal", va="top")
    fig.text(0.585, 0.035, f"Graph colours: research areas · chart: the code implementing them · snapshot {data['snapshot'][:7]}",
             fontsize=8.0, color=INK2, va="bottom")
    fig.savefig(os.path.join(fdir, f"f{fi:04d}.png"), facecolor=SURF)
    plt.close(fig)
    prev_vis = vis
print("frames", len(frames))
