"""Plot measured force and work errors after replaying the recorded M4 waves."""
import argparse
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from audit import DATA, METHODS, MOTIONS, SOURCE, measure, require, sha


def read_cases(level):
    seal = json.loads((DATA/"checks.json").read_bytes())
    raw = (DATA/"waves.json.gz").read_bytes()
    require(seal["source"] == SOURCE and seal["archive"] == sha(raw), "archive")
    runs = json.loads(gzip.decompress(raw))
    result = {}
    for motion in MOTIONS:
        for method in METHODS:
            case = f"{motion}-{method}"
            key = f"{case}-{level}"
            row = measure(runs[key], case, level)
            require(row["trace"] == seal["cases"][key]["trace"], "trajectory checksum")
            result[motion, method] = row
    return result


def plot(path, level):
    data = read_cases(level)
    ink, slate = "#142f48", "#485c6b"
    blue, coral = "#137a8a", "#c5512c"
    plt.rcParams.update({"text.color": ink, "font.size": 10, "axes.labelcolor": slate,
                         "xtick.color": slate, "ytick.color": ink, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.65))
    fig.subplots_adjust(left=.085, right=.985, bottom=.22, top=.66, wspace=.23)
    fig.text(.017, .914, "Gravity on a smooth periodic wave", weight="bold", size=18)
    step = "1/256" if level == 1 else "1/512"
    fig.text(.018, .845, f"64 gas cells   +   64 particles      /      4³ force mesh      /      "
             f"gravity step {step}      /      final time 1/128", color=slate, size=11)
    labels = ["Spectral", "Constant", "Linear"]
    for i, (ax, title, unit, field) in enumerate(zip(
            axes, ("Initial force error", "Gas work residual", "Total energy change"),
            ("RMS relative to continuum (%)", "Absolute value (10⁻⁶ code units)",
             "Absolute value (10⁻⁶ code units)"),
            (None, "gd", "total"), strict=True)):
        ax.set_title(title, loc="left", size=12, weight="bold", pad=29)
        legend = ("Gas", "Particles") if not i else ("Fixed grid", "Translating grid")
        ax.legend(handles=[Patch(color=c, label=l) for c, l in zip((blue, coral), legend, strict=True)],
                  frameon=False, loc="lower left", bbox_to_anchor=(0., 1.), ncol=2,
                  handlelength=1, borderaxespad=0, borderpad=.1, fontsize=9, columnspacing=1.25)
        series = []
        for j, (motion, color) in enumerate(zip(MOTIONS, (blue, coral), strict=True)):
            if not i:
                values = [100*data["fixed", m]["initial"][("gas", "particles")[j]] for m in METHODS]
            else:
                values = [1e6*abs(data[motion, m]["totals"][field]) for m in METHODS]
            series.extend(values)
            bars = ax.barh([x+(j-.5)*.33 for x in range(3)], values, height=.28, color=color)
            ax.bar_label(bars, labels=[f"{v:.3g}" for v in values], padding=4, color=ink, size=9)
        ax.set_yticks(range(3), labels if not i else [""]*3)
        ax.set_ylim(2.55, -.55)
        ax.set_xlim(0., 1.28*max(series))
        ax.locator_params(axis="x", nbins=5)
        ax.set_xlabel(unit, fontsize=9, labelpad=6)
        ax.tick_params(length=0, pad=5, labelsize=9)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e1e9ed", lw=.85)
        for side in ax.spines.values():
            side.set_visible(False)
    fig.text(.018, .039, "Gas work includes the change in particle potential energy due to gas transport.  "
             "All three methods use the same two gas clocks.", size=9.5, color=slate)
    fig.savefig(path, dpi=140, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--level", type=int, default=2, choices=(1, 2))
    args = parser.parse_args()
    plot(args.output, args.level)
