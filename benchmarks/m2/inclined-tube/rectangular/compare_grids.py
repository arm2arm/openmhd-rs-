"""Make the fixed-grid, common-time comparison from the published paths and archived measurements."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter

HERE = Path(__file__).resolve().parent
BLUE = "#005C99"
RUST = "#B44913"
INK = "#162C40"
GRAY = "#455E70"


def load():
    raw = (HERE/"through-32.json").read_bytes()
    source = (HERE.parent/"figure-15/readings.csv").read_bytes()
    if (sha256(raw).hexdigest() != "2933819153e696b05a8dee94000af39a1e9723f600232290689d20d2936eaba5"
            or sha256(source).hexdigest() != "5b57f964b6b3d7b2e8aeb1d3828b919640145ae91304a7b011d20979f41fe328"):
        raise ValueError("unrecognized measurement files")
    report = json.loads(raw)
    values = {}
    for row in csv.DictReader(source.decode().splitlines()):
        n = int(row["N"])
        if row["mesh"] != "fixed" or n not in (16, 32) or float(row["t"]) != 1/16:
            continue
        endpoint = report["cases"][f"fixed-{n}"]["history"][-1]
        if endpoint["time"] != 1/16:
            raise ValueError("different comparison times")
        key = {"B2": "energy_over_initial", "Bz": "mean_abs_axial_over_initial_rms"}[row["panel"]]
        values[row["panel"], n] = (float(row["estimate"]), float(row["lower_stroke"]),
                                    float(row["upper_stroke"]), endpoint[key])
    return values


def plot(out):
    values = load()
    plt.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42, "text.color": INK,
                         "axes.labelcolor": INK, "axes.edgecolor": "#CED8E0", "xtick.color": GRAY})
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.65))
    fig.subplots_adjust(left=.086, right=.965, bottom=.268, top=.665, wspace=.28)
    fig.text(.034, .909, "Inclined flux tube at t = 1/16", fontsize=20, weight="bold")
    fig.text(.035, .842, "Fixed meshes   /   N × N × 2N cells", color=GRAY, fontsize=11)
    handles = [Line2D([], [], marker="o", linestyle="", color=BLUE, ms=8, label="Figure 15"),
               Line2D([], [], marker="D", linestyle="", color=RUST, ms=7, label="OpenMHD-RS")]
    fig.legend(handles=handles, loc="upper right", bbox_to_anchor=(.976, .963), frameon=False,
               ncol=2, handlelength=1, columnspacing=1.5, fontsize=11)
    for ax, panel, title, limits, ticks, fmt in [
        (axes[0], "B2", "Magnetic energy / initial energy", (.962, 1.005),
         [.965, .975, .985, .995, 1.0], "%.3f"),
        (axes[1], "Bz", "Mean |axial field| / initial RMS field", (.00031, .00131),
         [.0004, .0006, .0008, .001, .0012], "%.4f"),
    ]:
        ax.set_title(title, fontsize=12, weight="bold", loc="left", pad=15, color=INK)
        ax.set(xlim=limits, ylim=(-.47, 1.62), xticks=ticks, yticks=[1, 0])
        ax.set_yticklabels(["N = 16", "N = 32"], color=INK, fontsize=10)
        ax.xaxis.set_major_formatter(FormatStrFormatter(fmt))
        ax.tick_params(length=0, pad=8)
        ax.grid(axis="x", color="#E1E9ED", linewidth=.8)
        for side in ["top", "left", "right"]:
            ax.spines[side].set_visible(False)
        for y, n in [(1, 16), (0, 32)]:
            p, lo, hi, x = values[panel, n]
            ax.plot([p, x], [y, y], color="#ACBEC8", lw=1.25, zorder=2)
            ax.errorbar(p, y, xerr=[[p-lo], [hi-p]], color=BLUE, fmt="o", ms=7,
                        capsize=5, elinewidth=1.8, capthick=1.8, zorder=3)
            ax.scatter(x, y, s=46, color=RUST, marker="D", zorder=4)
            for val, color in [(x, RUST), (p, BLUE)]:
                ax.annotate(f"{val:.6f}", (val, y), xytext=(0, 12), textcoords="offset points",
                            ha="center", color=color, fontsize=10, weight="bold")
    fig.text(.035, .117, "Blue bars show the effect of reading a printed line of finite width. Each run uses its own initial field.",
             color=GRAY, fontsize=10)
    fig.text(.035, .058, "Reference   Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, Fig. 15, p. 27  ·  CC BY 4.0",
             color=GRAY, fontsize=9)
    fig.savefig(out, dpi=180, facecolor="white", metadata={"CreationDate": None} if out.suffix == ".pdf" else None)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    plot(cli.parse_args().out)
