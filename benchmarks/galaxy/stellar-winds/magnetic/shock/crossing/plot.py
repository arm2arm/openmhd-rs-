"""Generate three measured comparisons using only the held-out tiles."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

from study import NEW, PHASES, SIZES, endpoint, estimate, partition, require, verify

INK = "#143049"
NOTE = "#455d70"
GRID = "#dbe6ed"
BLUE = "#194c79"
TEAL = "#007969"
OCHRE = "#a74b1b"
STYLE = {"flow": (BLUE, "o", "-", "Original offsets  ±0.20 h"),
         "quiet": (TEAL, "s", "--", "Reduced offsets  ±0.02 h")}
plt.rcParams.update({"font.size":11, "text.color":INK, "axes.labelcolor":NOTE,
                     "xtick.color":NOTE, "ytick.color":NOTE, "mathtext.default":"regular"})


def line(mode):
    c, marker, style, text = STYLE[mode]
    return dict(color=c, marker=marker, ls=style, label=text, lw=2.2, markersize=7,
                markerfacecolor="white", markeredgewidth=1.8)


def panel(ax, title, direction="y"):
    ax.set_axisbelow(True)
    ax.grid(axis=direction, color=GRID, lw=.9)
    ax.spines[:].set_visible(False)
    ax.set_title(title, fontsize=14, fontweight="bold", color=INK, loc="left", pad=10)
    ax.tick_params(length=0, pad=6)
    if direction == "y":
        ax.yaxis.set_major_locator(MaxNLocator(6))


def header(fig, title, subtitle, note, handles=None):
    fig.text(.055,.924,title,fontsize=21,weight="bold")
    fig.text(.055,.867,subtitle,fontsize=12,color=NOTE)
    handles = handles or [Line2D([], [], **line(m)) for m in STYLE]
    fig.legend(handles=handles, ncol=len(handles), loc="upper left", frameon=False,
               bbox_to_anchor=(.044,.836), handlelength=2.6, columnspacing=2.)
    fig.text(.055, .034, note, fontsize=10.6, color=NOTE)


def series(ax, mode, x, records):
    points = [[100*v for v in sample] for sample in zip(*records)]
    y = [mean(p) for p in points]
    err = [[v-min(p) for v,p in zip(y,points)], [max(p)-v for v,p in zip(y,points)]]
    ax.errorbar(x, y, yerr=err, capsize=4, elinewidth=1.2, **line(mode))


def offsets(rows):
    fig, (left,right) = plt.subplots(1,2,figsize=(11.2,6.35))
    fig.subplots_adjust(left=.09,right=.96,bottom=.2,top=.66,wspace=.26)
    header(fig, "Less jitter reduces the ratio error but costs field accuracy",
           "Three new tiles   •   volume-weighted mean absolute error at t = 0.6   •   whiskers span the tiles",
           "Core extends to 30% of the shock distance. The primary region extends to 60%. Each tile has equal weight.")
    panel(left, "Core F error (%)")
    panel(right, "Pressure and field error at N = 192 (%)")
    for mode in STYLE:
        group = [[endpoint(rows[mode,n,s]) for n in SIZES] for s in NEW]
        series(left, mode, SIZES, [[e["F_mae"] for e in seed] for seed in group])
        values = [[seed[-1][k] for k in ("p","Bz","core_Bz")] for seed in group]
        for x, column in enumerate(zip(*values)):
            v = [100*p for p in column]
            j = x + (-.18 if mode == "flow" else .18)
            right.bar(j, mean(v), width=.32, color=STYLE[mode][0])
            right.plot([j,j],[min(v),max(v)], lw=2, marker="_", color=INK)
            right.text(j,max(v)+.012,f"{mean(v):.3f}",ha="center",fontsize=10.6)
    left.set(xticks=SIZES, xlabel="Number of sites along the box", xlim=(86,202), ylim=(0,2.52))
    right.set(xticks=range(3), xticklabels=["Primary p","Primary Bz","Core Bz"], ylim=(0,.315))
    return fig


def histories(rows):
    fig, grid = plt.subplots(2,2,figsize=(11.2,8.75))
    fig.subplots_adjust(left=.09,right=.97,bottom=.113,top=.72,hspace=.46,wspace=.20)
    header(fig, "The nearest cells carry a lasting entropy excess",
           "N = 192   •   signed relative errors (%)   •   equal weight per cell ID and tile, bars span three tiles",
           "Before and after bracket the analytic crossing. The horizontal axis orders events, with unequal time intervals.")
    for i, (band,name) in enumerate(((.5,"Nearest"),(1.5,"Next"))):
        for j, (metric,tag) in enumerate((("F_error","F relative to 1"),("K_error","K relative to downstream"))):
            ax = grid[i,j]
            panel(ax,f"{name} pair   /   {tag}")
            ax.axhline(0,color=NOTE,lw=1)
            for mode in STYLE:
                values = [[estimate(rows[mode,192,s],192,band,event)[metric]
                           for event in PHASES] for s in NEW]
                series(ax,mode,range(len(PHASES)),values)
            ax.set(xticks=range(6),xticklabels=["Start","Before","After","2 h","4 h","End"],
                   xlim=(-.28,5.28), ylim=(-15,15) if j==0 else (-15,18))
    return fig


def placement(rows):
    fig, ax = plt.subplots(figsize=(11.2,6.15))
    fig.subplots_adjust(left=.235,right=.96,bottom=.19,top=.65)
    parts = [(.5,"Nearest pair",BLUE), (1.5,"Next pair",TEAL), ("rest","Remaining cells",OCHRE)]
    header(fig, "Keeping early heat local shifts error to other cells",
           "N = 192   •   contribution to core F mean absolute error at t = 0.6   •   three new tiles averaged",
           "Each pair contains 128 original labels. Normal sharing resumes after the shock travels two spacings.",
           [Patch(facecolor=c,label=label) for key,label,c in parts])
    panel(ax, "Contribution (percentage points)", "x")
    y = [3.4,2.4,1,0]
    for j,mode in zip(y, ("flow","local","quiet","quietlocal")):
        offset = 0.
        samples = [partition(rows[mode,192,s],192) for s in NEW]
        for key,label,c in parts:
            v = 100*mean(p[key]["mae"] for p in samples)
            ax.barh(j,v,left=offset,height=.69,color=c)
            ax.text(offset+v/2,j,f"{v:.2f}",color="white",ha="center",va="center",weight="bold",fontsize=10)
            offset += v
        ax.text(offset+.024,j,f"{offset:.3f}%",va="center",weight="bold")
    ax.set(yticks=y,yticklabels=["Original, shared","Original, local","Reduced offsets, shared",
                               "Reduced offsets, local"], xlim=(0,1.73))
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True,parents=True)
    records = verify()
    require(all(row.cells for row in records.values()), "incomplete comparison")
    for plot in (offsets, histories, placement):
        figure = plot(records)
        figure.savefig(folder / (plot.__name__+".png"),dpi=165)
        plt.close(figure)
