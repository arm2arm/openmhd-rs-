"""Plot measured SFR, launches and velocity-selected shell flux."""

from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from reduce import HERE, STEP_YR, TIMES, read_both

INK = "#162c3f"
SUB = "#425768"
PALETTE = {"wind": "#007367", "control": "#b34e1b"}


def draw(runs, output):
    mpl.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK,
        "axes.labelcolor": SUB, "axes.edgecolor": "#cbd6da", "axes.titleweight": "bold",
        "xtick.color": SUB, "ytick.color": SUB, "xtick.major.size": 0, "ytick.major.size": 0,
    })
    fig, grid = plt.subplots(2, 2, figsize=(11.8, 7.7))
    fig.subplots_adjust(left=0.095, right=0.97, bottom=0.145, top=0.795, wspace=0.26, hspace=0.47)
    fig.text(0.054, 0.936, "Star formation and gas escape in an isolated disk",
             fontsize=19, weight="bold")
    fig.text(0.055, 0.893, "200 Myr   /   5 Myr samples   /   Live halo, disk and bulge",
             color=SUB, fontsize=11)
    styles = {"wind": dict(color=PALETTE["wind"], lw=2.2),
              "control": dict(color=PALETTE["control"], lw=1.8, ls="--")}
    handles = [Line2D([], [], label=label, **styles[k])
               for k, label in [("wind", "Wind, η = 2"), ("control", "No wind")]]
    fig.legend(handles=handles, frameon=False, loc="upper right", ncol=2,
               bbox_to_anchor=(0.979, 0.919), handlelength=2.8, columnspacing=1.6)
    sfr, launches, out, unbound = grid.flatten()
    panels = [
        (sfr, "Net star formation", "5 Myr mean  (M☉ / yr)"),
        (launches, "Cumulative gas kicked in pairs", "Event mass  (million M☉)"),
        (out, "Gross outward flux at 20 kpc", "Outward flux  (M☉ / yr)"),
        (unbound, "Outward gas above escape speed", "Instantaneous mass  (thousand M☉)"),
    ]
    for ax, title, label in panels:
        ax.set_title(title, fontsize=12, loc="left", pad=10)
        ax.set_ylabel(label, labelpad=8)
        ax.set_xlim(0, 200)
        ax.set_xticks(range(0, 201, 50))
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="y", color="#e1e9ed", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(pad=5)
    for ax in (out, unbound):
        ax.set_xlabel("Time  (Myr)")
    for case, (_, _, feedback, flow) in runs.items():
        style = styles[case]
        rates = [(b["expected_msun"] - a["expected_msun"]) / STEP_YR
                 for a, b in zip(flow, flow[1:])]
        sfr.stairs(rates, TIMES, baseline=None, **style)
        launches.plot(TIMES, [a["launched_msun"] / 1e6 for a in feedback], **style)
        shell = [a["shells"]["20"] for a in flow]
        out.plot(TIMES, [s["out"] for s in shell], **style)
        unbound.plot(TIMES, [a["outward_unbound"] / 1000 for a in flow],
                     marker="o", markersize=3, **style)
    if all(q["shells"]["20"]["unbound_outside"] == 0
           for _, _, _, flow in runs.values() for q in flow):
        unbound.text(0.03, 0.94, "All detections inside 20 kpc", size=9,
                     color=SUB, transform=unbound.transAxes, va="top")
        unbound.set_ylim(top=unbound.get_ylim()[1] * 1.20)
    for ax, _, _ in panels:
        ax.set_ylim(bottom=0)
    fig.text(0.055, 0.035, "Launches can count the same gas again. Escape requires outward motion "
             "and positive orbital energy in the spherical potential.", size=9, color=SUB)
    fig.savefig(output, dpi=160, facecolor="white", metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    draw(read_both(HERE / "rows"), Path(HERE / "comparison.png"))
