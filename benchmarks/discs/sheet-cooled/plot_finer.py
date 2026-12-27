"""Plot the measured Cooled Sheet ladder and its registered linear reference."""

from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter

import check
import finer


def plot(folder):
    report = finer.review(folder)
    check.require(report["passed"], "unexpected finer comparison")
    fig, axes = plt.subplots(2, 2, figsize=(9.5, 6.2), gridspec_kw={"height_ratios": [1.32, 1]})
    fig.subplots_adjust(left=.093, right=.967, top=.827, bottom=.1, hspace=.42, wspace=.23)
    colors = ["#ae552a", "#2461a1", "#078473"]
    for column, (gas, gamma) in enumerate(check.GAMMAS.items()):
        upper, lower = axes[:, column]
        upper.set_title("γ = 2" if gas == "g2" else "γ = 5/3", fontsize=12, weight="bold", loc="left")
        upper.axhline(1., color="#b4bfc6", lw=.9)
        for side, color in zip(finer.SIDES, colors):
            raw = (folder/f"{gas}-{side}-half.txt").read_bytes()
            rows, _, _ = check.read(raw, gas, side, "half", report["binary"])
            upper.plot([r["t"] for r in rows], [r["dc"] for r in rows], lw=2, color=color, label=f"{side}²")
        upper.plot([i/16 for i in range(97)], [v[0] for v in check.reference(gamma)],
                   color="#1e252a", lw=1.5, ls=(0, (3, 2)), label="Linear reference")
        upper.set(xlim=(0, 6), ylim=(0.45, 3.08), xlabel="Time  Ωt")
        upper.set_yticks([.5, 1, 1.5, 2, 2.5, 3])
        data = report["comparison"][gas]
        lower.axhspan(.63, 5, color="#e8f4ed")
        lower.axhline(5, color="#546970", lw=1.2, ls=(0, (4, 3)))
        lower.text(33, 5.7, "5% limit", color="#3d535a", size=9)
        errors = [100*v for v in data["mode_errors"]]
        lower.loglog(finer.SIDES, errors, color="#5e7481", lw=1.6)
        for side, v, color in zip(finer.SIDES, errors, colors):
            lower.scatter(side, v, color=color, s=48, zorder=3)
            lower.annotate(f"{v:.2f}%", (side, v), xytext=(9, 3) if side < 128 else (-10, -5),
                           ha="left" if side < 128 else "right", textcoords="offset points", color=color, size=9)
        lower.set(xlim=(29, 143), ylim=(.63, 55), xlabel="Cells per side")
        lower.xaxis.set_major_locator(FixedLocator(finer.SIDES))
        lower.yaxis.set_major_locator(FixedLocator([1, 2, 5, 10, 20, 50]))
        for axis in (lower.xaxis, lower.yaxis):
            axis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
            axis.set_minor_locator(FixedLocator([]))
        for ax in (upper, lower):
            ax.set_axisbelow(True)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines[["bottom", "left"]].set_color("#adbcc4")
            ax.tick_params(length=3, colors="#364c57", labelsize=9)
            ax.grid(axis="y", alpha=.28, lw=.65)
    axes[0, 0].set_ylabel("Signed density amplitude  D")
    axes[1, 0].set_ylabel("Trajectory error  E (%)")
    fig.text(.093, .944, "Cooled radial waves at a common timestep", fontsize=15, weight="bold", color="#1e3541")
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(.082, .933),
               ncol=4, frameon=False, handlelength=2.8, fontsize=10)
    fig.savefig(folder/"waves.png", dpi=170)
    plt.close(fig)


if __name__ == "__main__":
    plot(Path(__file__).resolve().parent/"finer")
