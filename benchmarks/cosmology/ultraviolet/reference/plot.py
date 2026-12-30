"""Render only derived fixed-density histories from the verified joint result."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
BLUE, ORANGE, GREEN = "#1a5695", "#bb4227", "#047665"
TIME = [1.25, 1, .75, .5, .25, 0]
RED = ["16.8", "9", "4.62", "2.16", "0.78", "0"]


def panel(ax, title):
    ax.set_title(title, fontsize=11.2, weight="bold", color=INK, loc="left", pad=10)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6, colors=TEXT)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.set_xlim(1.25, 0)
    ax.set_xticks(TIME, RED)
    ax.axvspan(1.25, 1., color="#edf2f5", zorder=-2)
    ax.set_xlabel("Redshift", color=TEXT)


def trace(ax, rows, key, color, label, style="-", factor=1.):
    ax.plot([v["q"] for v in rows], [factor*v[key] for v in rows],
            color=color, label=label, lw=2.1, ls=style)


def figure(report):
    fig, grid = plt.subplots(2, 2, figsize=(12.2, 9.5))
    fig.subplots_adjust(left=.085, right=.962, bottom=.145, top=.79, wspace=.195, hspace=.64)
    fig.text(.055, .932, "A fixed-density gas cell under a changing UV background",
             fontsize=18, color=INK, weight="bold")
    fig.text(.055, .885, "One kilogram of primordial gas at one hydrogen nucleus per cubic metre. Both histories start at 20,000 K.",
             fontsize=10.6, color=TEXT)
    fig.text(.055, .848, "Shading marks the shared dark interval. Points in the top panels show the independent reference solution.",
             fontsize=10.6, color=TEXT)
    top, ion, loss, convergence = grid.flat
    panel(top, "Gas temperature (K)")
    panel(ion, "Ion fractions in the synthetic history (%)")
    panel(loss, "Integrated energy in the synthetic history (MJ/kg)")
    entries = []
    histories = report["histories"]
    table = []
    for key, label, color in (("zero", "Zero UV", BLUE), ("test", "Synthetic UV", ORANGE)):
        history = histories[key]
        finer = history["measured"]
        refs = history["rows"]
        trace(top, finer, "temperature", color, label)
        top.scatter([v["q"] for v in refs[::2]], [v["temperature"] for v in refs[::2]],
                    s=18, color="white", edgecolor=color, zorder=5)
        for actual, ref in zip(finer, refs, strict=True):
            table.append(dict(model=key, **actual, **{"reference_"+k: v for k, v in ref.items()
                                                        if k != "q"}))
        levels = sorted(history["levels"].items(), key=lambda pair: int(pair[0]))
        x = [int(n) for n, _ in levels]
        for term, style in (("state", "-"), ("integral", "--")):
            y = [case["errors"][term] for _, case in levels]
            convergence.loglog(x, y, marker="o", markersize=4, color=color, ls=style, lw=1.9)
        entries.append(Line2D([], [], lw=2.2, color=color, label=label))
    with open("history.csv", "w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=table[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    top.legend(frameon=False, loc="upper right", ncol=2, fontsize=9.5)
    top.set_ylim(0, 20500)
    top.set_yticks([0, 5000, 10000, 15000, 20000], ["0", "5,000", "10,000", "15,000", "20,000"])
    for key, color, label in (("hii", ORANGE, "H II"), ("heii", GREEN, "He II"),
                              ("heiii", BLUE, "He III")):
        trace(ion, finer, key, color, label, factor=100)
        ion.scatter([v["q"] for v in refs[::2]], [100*v[key] for v in refs[::2]],
                    s=16, color="white", edgecolor=color, zorder=5)
    ion.set_ylim(-3, 104)
    ion.legend(loc="center right", frameon=False, fontsize=9.6)
    for key, color, label in (("photo", ORANGE, "UV gain"), ("atomic", GREEN, "Atomic loss"),
                              ("cmb", BLUE, "CMB loss")):
        trace(loss, finer, key, color, label, factor=1e-6)
    loss.legend(loc="center left", frameon=False, fontsize=9.5)
    loss.set_ylim(bottom=0)
    convergence.set_title("Maximum scaled error over all 41 observations", loc="left",
                          fontsize=11.2, color=INK, weight="bold", pad=10)
    convergence.spines[:].set_visible(False)
    convergence.tick_params(which="both", length=0, pad=5, colors=TEXT)
    convergence.set_xticks(x, [f"{n:,}" for n in x])
    convergence.set_xlabel("Steps per 0.25 in log₁₀(1 + z)", color=TEXT)
    convergence.minorticks_off()
    convergence.grid(axis="y", color=GRID, lw=.9)
    convergence.axhline(.001, color=TEXT, ls=":", lw=1.2)
    convergence.legend(handles=entries+[Line2D([], [], color=INK, lw=1.8, ls=style, label=term)
                       for term, style in [("State", "-"), ("Budget", "--")]],
                       frameon=False, ncol=2, fontsize=9, loc="lower left", columnspacing=1.0)
    fig.text(.055, .047, "Only the radiation and elapsed time follow expansion. The cell volume is fixed. The dotted line marks the finest-step limit.",
             fontsize=9.7, color=TEXT)
    fig.savefig("history.png", dpi=155)


if __name__ == "__main__":
    content = Path("report.json").read_bytes()
    if sha256(content).hexdigest() != sys.argv[1]:
        raise ValueError("unexpected report")
    figure(json.loads(content))
    print(json.dumps(dict(matplotlib=matplotlib.__version__,
                          outputs={f: sha256(Path(f).read_bytes()).hexdigest()
                                   for f in ("history.csv", "history.png")})))
