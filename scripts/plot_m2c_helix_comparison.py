"""Draw the measured spatial error of two physical fields on the same moving mesh."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter


def verified(directory, field):
    payload=(directory/"summary.json").read_bytes()
    proof=json.loads((directory/"reduction.json").read_bytes())
    summary=json.loads(payload)
    if (hashlib.sha256(payload).hexdigest()!=proof["receipt"]["outputs"]["summary.json"]["sha256"]
            or summary["source"]!=proof["source"] or summary.get("field","advection")!=field
            or [v["planes"] for v in summary["levels"]]!=[8,16,32]):
        raise ValueError(f"unverified {field} spatial series")
    return summary


def draw(advection,stationary,output):
    datasets=[(verified(advection,"advection"),"Translating helix · k = (1, 1, 1)","#146876","o"),
              (verified(stationary,"stationary"),"Stationary helix · k = (1, 1, 2)","#ab4b29","s")]
    fig,(ax,pair)=plt.subplots(1,2,figsize=(9.4,4.0),layout="constrained")
    for data,label,color,marker in datasets:
        levels=data["levels"]
        x=[lev["planes"] for lev in levels]
        e=[100*lev["runs"][0]["relative_l1"]["final"] for lev in levels]
        ax.plot(x,e,marker=marker,lw=2.2,ms=6,color=color,label=label)
        ax.annotate(f"{e[-1]:.3g}%",(x[-1],e[-1]),xytext=(5,0),textcoords="offset points",
                    va="center",fontsize=9,color=color)
        pair.plot(x,[lev["timestep_field_rms"] for lev in levels],marker=marker,lw=2.2,
                  ms=6,color=color)
    ax.set(ylabel="Relative L1 error in B",title="Final field versus analytic cell average")
    pair.set(ylabel="Volume-weighted RMS difference in B",title="Response to halving the timestep")
    for a in (ax,pair):
        a.set_xscale("log",base=2)
        a.set_yscale("log")
        a.set_xticks([8,16,32],labels=["8³","16³","32³"])
        a.set_xlabel("Voronoi cells in the unit cube")
        a.set_xlim(7.2,44)
        a.grid(which="major",color="#d9e2e3",lw=.75)
        a.set_axisbelow(True)
        a.spines[["right","top"]].set_visible(False)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y,_:f"{y:g}%"))
    handles,labels=ax.get_legend_handles_labels()
    fig.legend(handles,labels,loc="outside lower center",ncol=2,frameon=False,fontsize=9)
    fig.savefig(output,dpi=200,facecolor="white",bbox_inches="tight")
    plt.close(fig)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("advection",type=Path)
    p.add_argument("stationary",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    draw(a.advection,a.stationary,a.output)
