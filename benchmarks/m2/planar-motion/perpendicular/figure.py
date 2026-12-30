"""Draw the measured 3D transverse shock and both independent resolution series."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from reduction import TIME, jump

COLORS = {"fixed":"#23589d", "moving":"#00866c"}
MARKERS = {"fixed":"o", "moving":"D"}
INK, TEXT, GRID = "#123349", "#425c70", "#d9e5ed"
FIELDS = (("rho", "Density"), ("p", "Gas pressure"), ("bz", "Transverse field Bz"))
plt.rcParams.update({"font.size":11, "text.color":INK, "xtick.color":TEXT, "ytick.color":TEXT,
                     "axes.labelcolor":TEXT, "axes.titlecolor":INK})


def load(folder, table):
    with (folder/(table+".csv")).open() as stream:
        return [r for r in csv.DictReader(stream) if float(r["time"]) == TIME]


def plot(folder):
    summary = load(folder,"snapshots")
    cells = load(folder,"cells")
    s, r, p, b = map(float,jump())
    normal = {"rho":1., "p":.6, "bz":.8}
    star = {"rho":r, "p":p, "bz":b}
    fig, grid = plt.subplots(2, 3, figsize=(13.4,8.35), sharex="row")
    fig.subplots_adjust(left=.071,right=.965,top=.76,bottom=.165,wspace=.265,hspace=.56)
    fig.text(.047,.929,"A perpendicular shock in the 3D vector-potential solver",
             weight="bold",size=21)
    fig.text(.047,.882,"Two colliding streams   •   Initial magnetic pressure 0.32   •   t = 3/32",
             color=TEXT,size=12)
    marks = [Line2D([],[],color=INK,linestyle="--",label="Exact discontinuities")]
    for mode,color in COLORS.items():
        marks.append(Line2D([],[],color=color,marker=MARKERS[mode],label=mode.title()+" cells"))
    fig.legend(handles=marks,loc="upper left",bbox_to_anchor=(.04,.861),ncol=3,frameon=False)
    for k,(key,label) in enumerate(FIELDS):
        top,bottom = grid[:,k]
        for ax in (top,bottom):
            ax.set_axisbelow(True)
            ax.spines[:].set_visible(False)
            ax.grid(axis="y",color=GRID)
            ax.tick_params(length=0,pad=6,which="both")
        top.set_title(label+"   /   N = 64",loc="left",weight="bold",size=13,pad=12)
        top.step([-.1875,-s*TIME,s*TIME,.1875], [normal[key],star[key],normal[key],normal[key]],
                 where="post",lw=1.6,ls="--",color=INK)
        for mode,color in COLORS.items():
            samples = [q for q in cells if q["mode"]==mode and int(q["n"])==64 and float(q["weight"])>0]
            if samples:
                top.plot([float(q["center"])-.5 for q in samples],
                         [float(q[key]) for q in samples],lw=1.5,color=color,marker=MARKERS[mode],ms=3.1)
            scores = [q for q in summary if q["mode"]==mode]
            if scores:
                x = [int(q["n"]) for q in scores]
                y = [100*float(q[key+"_l1"]) for q in scores]
                bottom.plot(x,y,color=color,lw=2,marker=MARKERS[mode],ms=5.5)
        top.set_xlim(-.191,.191)
        top.set_xticks([-.15,-.075,0.,.075,.15],["−.15","−.075","0",".075",".15"])
        top.set_xlabel("Position x − 1/2",labelpad=7)
        top.margins(y=.10)
        bottom.set_title(("Bz" if key == "bz" else label)+"   /   Relative L1 (%)",loc="left",weight="bold",size=13,pad=12)
        bottom.set_xscale("log",base=2)
        bottom.set_xlim(14,73)
        bottom.set_xticks([16,32,64],["16","32","64"])
        bottom.set_ylim(bottom=0.)
        bottom.set_xlabel("Axial cells N",labelpad=7)
        bottom.scatter([64],[5],s=100,color="#a64a1a",marker="_",lw=2,zorder=5)
        bottom.set_ylim(top=max(bottom.get_ylim()[1],5.8))
    fig.text(.047,.071,"The top panels show cell values at their centroids. Errors below use exact averages over each measured interval.",
             size=10.6,color=TEXT)
    fig.text(.047,.039,"The orange mark gives the 5% finest-grid limit. Each simulation uses N × 4 × 4 periodic Voronoi cells.",
             size=10.6,color=TEXT)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    folder = parser.parse_args().directory
    plot(folder).savefig(folder/"perpendicular.png",dpi=165)
