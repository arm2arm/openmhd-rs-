"""Render only the verified member sets and their assigned gas measurements."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK, TEXT, GRID = "#142f44", "#415c70", "#dce6ec"
COLOURS = {32: "#c14621", 64: "#116495"}
EPOCHS = ("start", "end")


def members(snapshot):
    centre = snapshot["field"]["centre"]
    points = {}
    for row, label, xyz in snapshot["field"]["dark"]:
        if label == snapshot["group"]["leader"]:
            points[row] = tuple((v-c+25) % 50 - 25 for v, c in zip(xyz, centre))
    if sorted(points) != snapshot["group"]["members"]:
        raise ValueError("partial component")
    return points


def draw():
    raw = Path("comparison.json").read_bytes()
    if sha256(raw).hexdigest() != sys.argv[1]:
        raise ValueError("comparison digest")
    source = json.loads(raw)
    points, peaks = {}, {}
    for epoch in EPOCHS:
        for n in (32, 64):
            name = f"{epoch}-{n}.json"
            body = Path(name).read_bytes()
            if sha256(body).hexdigest() != source["inputs"][name]:
                raise ValueError("field digest")
            points[epoch, n] = members(json.loads(body))
            values = source["snapshots"][epoch]["samples"][str(n)]["component"]
            peaks[epoch, n] = values["peak_density_ratio"]
    extent = max(abs(v) for rows in points.values() for pos in rows.values() for v in pos[:2])
    half = max(.5, 1.15*extent)
    plt.rcParams.update({"axes.labelcolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT,
                         "text.color": INK, "axes.edgecolor": GRID, "font.size": 11,
                         "font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(15, 6.7), facecolor="white", dpi=148)
    fig.text(.055, .905, "The same region of the box at two resolutions",
             fontsize=22, weight="bold")
    fig.text(.055, .843, "Dark particles in the groups containing each source anchor",
             fontsize=13, color=TEXT)
    marks = [Line2D([], [], linestyle="none", marker="X", color=COLOURS[32], markersize=9),
             Line2D([], [], linestyle="none", marker="o", color=COLOURS[64], markersize=7)]
    fig.legend(marks, ["32³", "64³"], ncol=2, loc="center right",
               bbox_to_anchor=(.96, .853), frameon=False, handletextpad=.1, fontsize=13)
    for k, epoch in enumerate(EPOCHS):
        ax = fig.add_axes([.055+.335*k, .215, .265, .54])
        ax.set_aspect("equal", adjustable="box")
        for n in (64, 32):
            rows = points[epoch, n]
            x, y, _ = zip(*rows.values())
            ax.scatter(x, y, marker="o" if n == 64 else "X", color=COLOURS[n],
                       s=23 if n == 64 else 67, edgecolors="white", linewidths=.48,
                       alpha=.77 if n == 64 else 1, zorder=3 if n == 64 else 4)
        ax.set(xlim=(-half, half), ylim=(-half, half), xlabel="Δx (comoving Mpc/h)")
        if not k:
            ax.set_ylabel("Δy (comoving Mpc/h)")
        ax.grid(color=GRID, linewidth=.6)
        a = source["snapshots"][epoch]["a"]
        ax.set_title(f"a = {a:.3f}", fontsize=14, fontweight="bold", color=INK, pad=10)
        label = "   ·   ".join(f"{n}³   {len(points[epoch, n])} members" for n in (32, 64))
        ax.text(.5, -.224, label, transform=ax.transAxes, ha="center", color=TEXT)
    ax = fig.add_axes([.72, .215, .226, .54])
    ax.set_title("Peak gas density / threshold", fontweight="bold", color=INK, pad=10)
    ax.axhline(1., color=INK, linestyle="--", linewidth=1.2)
    ax.grid(axis="y", color=GRID, linewidth=.6)
    for i, epoch in enumerate(EPOCHS):
        for j, n in enumerate((32, 64)):
            value = peaks[epoch, n]
            x = i+(j-.5)*.37
            ax.bar(x, value, width=.33, color=COLOURS[n], zorder=3)
            ax.annotate(f"{value:.3f}", (x, value), xytext=(0, 5),
                        textcoords="offset points", ha="center", fontsize=10)
    ax.set_xticks([0, 1], ["a = 0.200", "a = 0.205"])
    ax.set_ylim(0, 1.18*max(1., *peaks.values()))
    ax.set_xlim(-.53, 1.53)
    ax.text(.5, -.224, "Dashed line = star formation threshold",
            transform=ax.transAxes, ha="center", color=TEXT)
    fig.text(.055, .039, "Offsets are relative to the opening 64³ anchor. Membership and spatial "
             "comparisons use all three coordinates. Both 32³ groups fall below 64 dark particles.",
             color=TEXT, fontsize=10.4)
    path = Path("hosts.png")
    fig.savefig(path)
    print(json.dumps(dict(output=sha256(path.read_bytes()).hexdigest(),
                          matplotlib=matplotlib.__version__), sort_keys=True))


if __name__ == "__main__":
    draw()
