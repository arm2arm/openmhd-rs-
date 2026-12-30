"""Draw the measured startup comparison, site controls and frozen budgets."""
import argparse
from pathlib import Path
from math import fsum

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from compare import verify, region, SIZES, STARTS
from budget import SPEED

INK = "#162e44"
NOTE = "#455d70"
GRID = "#dbe6ed"
STYLE = {
    "flow": ("#194C79", "o", "-", "Moving"),
    "fixed": ("#AD411E", "^", "--", "Fixed"),
    "hold": ("#85612A", "s", "-.", "Fixed then moving"),
    "park": ("#795298", "D", ":", "Moving then fixed"),
    "quiet": ("#007A69", "v", "-", "Moving, less jitter"),
    "inner": ("#AD411E", "s", "--", "Less jitter near centre"),
    "outer": ("#795298", "^", "-.", "Less jitter outside"),
}
SITES = ("flow", "quiet", "inner", "outer")
plt.rcParams.update({"font.size":11, "text.color":INK, "axes.labelcolor":NOTE,
                     "xtick.color":NOTE, "ytick.color":NOTE, "mathtext.default":"regular"})


def line(mode):
    c, m, ls, _ = STYLE[mode]
    return dict(color=c, marker=m, ls=ls, markerfacecolor="white", markeredgewidth=1.8,
                lw=2.2 if mode in ("flow","quiet") else 1.8, markersize=7)


def axes(ax, title, direction="y"):
    ax.set_axisbelow(True)
    ax.grid(axis=direction, color=GRID, lw=.9)
    ax.spines[:].set_visible(False)
    ax.set_title(title, fontsize=14, fontweight="bold", color=INK, loc="left", pad=10)
    ax.tick_params(length=0, pad=5)
    ax.yaxis.set_major_locator(MaxNLocator(5))


def header(fig, title, subtitle, note, modes, top, columns):
    fig.text(.055,.926,title,fontsize=22,weight="bold")
    fig.text(.055,.874,subtitle,fontsize=12,color=NOTE)
    handles = [Line2D([], [], **line(m), label=STYLE[m][3]) for m in modes]
    fig.legend(handles=handles, ncol=columns, loc="upper left", frameon=False,
               bbox_to_anchor=(.045,top), handlelength=2.75, columnspacing=2.2)
    fig.text(.055, .029, note, fontsize=10.4, color=NOTE)


def startup(rows, directory):
    fig, grid = plt.subplots(2, 2, sharex=True, figsize=(10.8, 8.5))
    fig.subplots_adjust(left=.095, right=.97, top=.7, bottom=.13, wspace=.23, hspace=.34)
    header(fig, "Mesh motion in a damped magnetic shock",
           "Volume-weighted mean absolute cell errors at t = 0.6. The core covers half of the measurement region.",
           "The switch follows two nominal spacings of shock travel. Less jitter means ten times smaller initial offsets.",
           STARTS, .85, 3)
    panels = [
        ("core","Bz_per_mass","Field per mass in the core"),
        ("core","entropy","Entropy proxy in the core"),
        ("primary","p","Pressure in the inner 60%"),
        ("primary","Bz","Tangential field in the inner 60%"),
    ]
    for ax, (zone, key, title) in zip(grid.flat, panels):
        axes(ax,title)
        ax.set_xticks(SIZES)
        ax.set_xlim(89,199)
        for mode in STARTS:
            vals = []
            for n in SIZES:
                r = rows[mode,n]
                vals.append(float("nan") if r.run.stop is not None else 100*region(r, zone)[key].mae)
            ax.plot(SIZES,vals,**line(mode))
        ax.set_ylim(bottom=0, top=ax.get_ylim()[1]*1.07)
    for ax in grid[:,0]:
        ax.set_ylabel("Mean absolute error (%)",labelpad=9)
    for ax in grid[1,:]:
        ax.set_xlabel("Nominal resolution N",labelpad=7)
    fig.savefig(directory/"startup.png",dpi=170,facecolor="white")
    plt.close(fig)


def where(rows, directory):
    fig, grid = plt.subplots(1,2,figsize=(11.2,6.5))
    fig.subplots_adjust(left=.095,right=.96,top=.635,bottom=.2,wspace=.31)
    header(fig, "Changing the jitter in just eight columns",
           "Moving sites throughout. The centre group initially spans four spacings on either side of the midplane.",
           "The cumulative share sums the volume-weighted absolute cell errors in F = Bz / (0.8 ρ) from the centre out.",
           SITES, .846, 2)
    ax, radial = grid
    axes(ax,"Core error at t = 0.6")
    axes(radial,"Location of the core error")
    for mode in SITES:
        vals = [float("nan") if rows[mode,n].run.stop is not None else
                100*region(rows[mode,n])["Bz_per_mass"].mae for n in SIZES]
        ax.plot(SIZES,vals,**line(mode))
        r = rows[mode,192]
        if r.run.stop is None:
            v = [(abs(x),w*abs(e)) for x,w,e,_ in r.bins]
            total = fsum(z for _,z in v)
            cut = [0,1,2,3,4,5,6,.3*SPEED*.6*192/6]
            y = [100*fsum(z for x,z in v if x < c)/total for c in cut]
            radial.plot(cut,y,**line(mode))
    ax.set_xticks(SIZES)
    ax.set_xlim(89,199)
    ax.set_ylim(bottom=0,top=ax.get_ylim()[1]*1.05)
    ax.set_ylabel("Mean absolute error (%)", labelpad=8)
    ax.set_xlabel("Nominal resolution N", labelpad=7)
    radial.set_xlim(-.15,6.8)
    radial.set_xticks(range(7))
    radial.set_ylim(-3,105)
    radial.set_yticks(range(0,101,20))
    radial.set_ylabel("Share of core error (%)", labelpad=8)
    radial.set_xlabel("Distance from centre in units of h", labelpad=7)
    fig.savefig(directory/"location.png",dpi=170,facecolor="white")
    plt.close(fig)


def changes(rows, directory):
    groups = ("flow", "quiet")
    items = [
        ("curl", "Fitted curl"), ("exchange", "Mass exchange"),
        ("volume", "Volume change"), ("damping", "Potential damping"),
        ("delta", "Actual ΔF"), ("passive", "Passive label"),
        ("tracer", "With stretching"), ("residual", "ΔF less tracer"),
    ]
    fig, grid = plt.subplots(1, 2, sharey=True, figsize=(11.4,6.8))
    fig.subplots_adjust(left=.215,right=.955,top=.69,bottom=.18,wspace=.18)
    header(fig, "Field per mass in one gas substep",
           "Volume-weighted mean absolute changes in the core at N = 192, measured on the same gas motion per replay.",
           "The first four terms sum to ΔF in each cell before taking magnitudes. Values use a logarithmic horizontal scale.",
           groups, .85, 2)
    for i, label in enumerate(("First checkpoint ≥ 0.125", "First checkpoint ≥ 0.30")):
        ax = grid[i]
        axes(ax, label, direction="x")
        ax.set_yticks(range(len(items)),[name for _,name in items])
        ax.set_ylim(len(items)-.5,-.5)
        ax.axhline(3.5,color="#9baebd", lw=.9)
        ax.axhline(4.5,color="#9baebd", lw=.9)
        ax.set_xscale("log")
        ax.set_xlim(3e-5, .15)
        ax.set_xticks([.0001,.001,.01,.1],["0.0001","0.001","0.01","0.1"])
        ax.tick_params(which="minor", length=0)
        ax.set_xlabel("Mean absolute change (%)",labelpad=9)
        for j, mode in enumerate(groups):
            row = rows[mode,192]
            if len(row.probes) > i:
                values = row.probes[i].values
                x = [100*values[key].mae for key,_ in items]
                y = [idx+(2*j-1)*.114 for idx,_ in enumerate(items)]
                ax.plot(x,y,**{**line(mode),"ls":"none"})
    fig.savefig(directory/"transport.png",dpi=170,facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    args = parser.parse_args()
    args.directory.mkdir(exist_ok=True,parents=True)
    data = verify()
    startup(data, args.directory)
    where(data, args.directory)
    changes(data, args.directory)
