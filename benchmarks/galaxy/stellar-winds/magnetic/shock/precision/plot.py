"""Plot the measured signed bias and the absolute cell errors at t = 0.6."""
from pathlib import Path
import argparse

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from reduce import SIZES, load

STYLE = {
    "abrupt": ("#194C79", "o", "-", "Abrupt return"),
    "turn": ("#B64F19", "s", "--", "Rotating return"),
    "wide": ("#008075", "D", ":", "Abrupt, wider box"),
}


def draw(rows, field, out):
    ink, gray = "#142D43", "#445b70"
    plt.rcParams.update({"font.size": 11, "text.color": ink, "axes.labelcolor": gray,
                         "xtick.color": gray, "ytick.color": gray, "mathtext.default": "regular"})
    fig, grid = plt.subplots(2, 2, sharex=True, figsize=(10, 8))
    fig.subplots_adjust(left=.105, bottom=.14, right=.97, top=.748, wspace=.2, hspace=.16)
    fig.text(.055, .922, f"Damped magnetic shock at B = {field:g}", size=22, weight="bold")
    fig.text(.055, .877, "Inner 60% of the shocked gas at t = 0.6, weighted by cell volume.", color=gray, size=12)
    visible = [mode for mode in STYLE if any((field,mode,n) in rows for n in SIZES)]
    handles = [
        Line2D([], [], color=c, marker=m, lw=2, markerfacecolor="white", markeredgewidth=2,
               markersize=7, ls=ls, label=name)
        for c, m, ls, name in (STYLE[key] for key in visible)
    ]
    fig.legend(handles=handles, ncol=3, frameon=False, loc="upper left",
               bbox_to_anchor=(.045, .858), handlelength=2.7, columnspacing=2.5)
    for col, (key, title) in enumerate((("p","Gas pressure"), ("Bz","Tangential field $B_z$"))):
        for row, metric in enumerate(("Signed bias (%)", "Mean absolute error (%)")):
            ax = grid[row,col]
            if not row:
                ax.set_title(title, fontsize=14, fontweight="bold", color=ink, loc="left", pad=10)
            ax.set_axisbelow(True)
            ax.grid(axis="y", color="#E0E7EE", linewidth=.9)
            ax.spines[:].set_visible(False)
            ax.axhline(0, color="#91A3B1", lw=1.1)
            ax.tick_params(length=0, pad=6)
            ax.yaxis.set_major_locator(MaxNLocator(5))
            ax.set_xticks(SIZES)
            ax.set_xlim(88,200)
            ax.margins(y=.16)
            if not col:
                ax.set_ylabel(metric, labelpad=9)
            if row:
                ax.set_xlabel("Nominal resolution N", labelpad=8)
            for mode in visible:
                c, marker, style, _ = STYLE[mode]
                series = [(n, rows[field,mode,n]) for n in SIZES if (field,mode,n) in rows]
                y = [float("nan") if r.stop is not None else
                     100*r.snapshots[-1].zones["primary"][1][key][row] for _,r in series]
                ax.plot([n for n,_ in series], y, color=c, marker=marker, linestyle=style,
                        markersize=8 if mode=="abrupt" else 6, markeredgewidth=1.8,
                        markerfacecolor="white", lw=2.05)
            if row:
                ax.set_ylim(bottom=0)
    note = "Spacing h = 6/N.  The wider box moves the return field and outer velocity jump 50% farther away."
    if any(r.stop is not None for (b,_,_),r in rows.items() if b == field):
        note = "Stability stops omit endpoints. See the run table for incomplete cases."
    fig.text(.055,.032,note,color=gray,size=10)
    fig.savefig(out,dpi=170,facecolor="white")
    plt.close(fig)


def contrast(rows, field, out):
    """Only matched boxes, in physical sequence from the return layer to the core."""
    ink, gray = "#142D43", "#445b70"
    pairs = [n for n in SIZES if all((field, mode, n) in rows and
             rows[field, mode, n].stop is None for mode in ("abrupt", "turn"))]
    if not pairs:
        raise ValueError("no complete pairs")
    fig, grid = plt.subplots(2, 2, figsize=(10, 8.3))
    fig.subplots_adjust(left=.095, bottom=.125, right=.965, top=.735, wspace=.23, hspace=.51)
    fig.text(.054, .932, "Where the return field matters", size=22, weight="bold", color=ink)
    fig.text(.054, .886, f"Mean absolute cell error (%) at B = {field:g}.  Each pair starts from identical gas and sites.",
             size=12, color=gray)
    quant = [
        (0,"return","magnetic_stress","Fitted normal stress at the return","Initial magnetic stress"),
        (1,"return","gas_pressure","Early gas response at the return","Pressure at the first step ending at or after 0.125"),
        (-1,"shoulder","p","Shoulder pressure","30–60% of the shock distance, t = 0.6"),
        (-1,"core","Bz_per_mass","Field per mass in the core","Inner 30% of the shock distance, t = 0.6"),
    ]
    for ax, (i, zone, key, title, subtitle) in zip(grid.flat, quant):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#E0E7EE", linewidth=.9)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.text(0, 1.17, title, transform=ax.transAxes, fontsize=13, color=ink, weight="bold")
        ax.text(0, 1.055, subtitle, transform=ax.transAxes, fontsize=9.5, color=gray)
        for mode, shift in [("abrupt", -.18),("turn", .18)]:
            color, _, _, label = STYLE[mode]
            vals = [100*rows[field,mode,n].snapshots[i].zones[zone][1][key].mae for n in pairs]
            bars = ax.bar([j+shift for j in range(len(pairs))], vals, width=.33,
                          color=color, label=label)
            ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=9.5, color=color)
        ax.set_xticks(range(len(pairs)), [f"N={n}" for n in pairs])
        ax.set_ylim(bottom=0, top=ax.get_ylim()[1]*1.18)
    handles, labels = grid[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,ncol=2,frameon=False,loc="upper left",bbox_to_anchor=(.045,.866))
    fig.text(.054,.038,"The core metric is the error in Bz / (B ρ) relative to unity.  Only paired, completed width-six cases appear.",
             color=gray,size=10)
    fig.savefig(out,dpi=170,facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--field", type=float, default=0.8, choices=(0.8,0.4))
    parser.add_argument("--contrast", type=Path)
    args = parser.parse_args()
    rows = load()
    draw(rows, args.field, args.out)
    if args.contrast:
        contrast(rows, args.field, args.contrast)
