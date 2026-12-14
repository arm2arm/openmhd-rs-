"""Plot measured rates and signed residuals at the finest common gravity timestep."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from archive import CASES, load


def plot(path):
    rows = load()
    level = 2 if all(case+"-2" in rows for case in CASES) else 1

    def get(n, m, method="linear"):
        return rows[f"drift-{method}-g{n}p{m}-sub2-{level}"]

    ink, gray = "#18364b", "#45596c"
    colors = ("#146c81", "#bf552d")
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": ink, "font.size": 10,
                         "axes.labelcolor": gray, "xtick.color": gray, "ytick.color": ink})
    fig, panels = plt.subplots(1, 2, figsize=(12.4, 5))
    fig.subplots_adjust(left=.095, right=.985, top=.665, bottom=.22, wspace=.34)
    fig.text(.017, .911, "Gravity on a translating mesh", size=18, weight="bold")
    fig.text(.018, .837, f"8³ gas cells    /    8³ live particles    /    translation speed 1/8    /    "
             f"gravity step 1/{256*level}    /    final time 1/128", size=11, color=gray)
    for k, (ax, title, labels, unit) in enumerate(zip(
            panels, ("Linear reconstruction · motion rate", "Gas work residual over the run"),
            (("Smooth initial", "Particle initial", "Run average"),
             ("Spectral", "Constant", "Linear")),
            ("10⁻⁶ energy units per unit time", "10⁻⁶ energy units"), strict=True)):
        ax.set_title(title, loc="left", size=12, weight="bold", pad=29)
        ax.legend(handles=[Patch(color=c, label=f"{m}³ force grid") for c, m in
                           zip(colors, (8, 16), strict=True)],
                  frameon=False, loc="lower left", bbox_to_anchor=(0., 1.), ncol=2,
                  handlelength=1, borderaxespad=0, borderpad=.1, fontsize=9, columnspacing=1.25)
        values = []
        for j, (m, color) in enumerate(zip((8, 16), colors, strict=True)):
            trial = get(8, m)
            if not k:
                line = [trial["initial"]["analytic_rate"], trial["initial"]["sampled_rate"],
                        128*trial["totals"]["motion"]]
            else:
                line = [get(8, m, method)["totals"]["gd"] for method in ("spectral", "constant", "linear")]
            line = [x*1e6 for x in line]
            values.extend(line)
            bars = ax.barh([i+(j-.5)*.34 for i in range(3)], line, color=color, height=.28)
            ax.bar_label(bars, labels=[f"{v:.3g}" for v in line], padding=4, color=ink, size=9)
        low, high = min(0., min(values)), max(0., max(values))
        margin = .15*(high-low)
        ax.set_xlim(low-margin if low else 0., high+margin)
        ax.axvline(0., color="#7894a4", lw=.9)
        ax.set_ylim(2.55, -.55)
        ax.set_yticks(range(3), labels)
        ax.set_axisbelow(True)
        ax.grid(axis="x", color="#e1e9ed", lw=.85)
        ax.locator_params(axis="x", nbins=5)
        ax.set_xlabel(unit, fontsize=9, labelpad=6)
        ax.tick_params(length=0, pad=5, labelsize=9)
        for side in ax.spines.values():
            side.set_visible(False)
    fig.text(.018, .04, "Smooth initial uses the analytic density mode.  Particle initial and the run average "
             "use the same 512 particles on both grids.", size=9.5, color=gray)
    fig.savefig(path, facecolor="white", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(parser.parse_args().output)
