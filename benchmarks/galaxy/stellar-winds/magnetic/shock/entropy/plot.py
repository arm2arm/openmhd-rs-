"""Draw the measured entropy budgets and controls directly from verified rows."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from summarize import BANDS,BRANCHES,MODES,PHASES,SEEDS,bounds,groups,verify,require

INK="#142e43"
GREY="#455d70"
GRID="#dce6ee"
GAS="#265d8b"
HEAT="#c56b2f"
ADVECT="#008072"
TITLES={"field":"Carried field", "gas":"Gas only"}
MESH={"flow":"original offsets","quiet":"reduced offsets"}
plt.rcParams.update({"font.size":11,"text.color":INK,"xtick.color":GREY,
                     "ytick.color":GREY,"axes.labelcolor":GREY})


def header(fig,title,subtitle,note,handles):
    fig.text(.055,.927,title,fontsize=20.5,weight="bold")
    fig.text(.055,.87,subtitle,fontsize=11.8,color=GREY)
    fig.legend(handles=handles,loc="upper left",ncol=len(handles),frameon=False,
               bbox_to_anchor=(.044,.845),handlelength=2.2,columnspacing=1.6)
    fig.text(.055,.027,note,fontsize=10.4,color=GREY)


def panel(ax,title):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color=GRID)
    ax.tick_params(length=0,pad=5)
    ax.set_title(title,loc="left",weight="bold",fontsize=13.8,color=INK,pad=10)


def compare(stats):
    fig,axes=plt.subplots(1,2,figsize=(11.6,6.6))
    fig.subplots_adjust(left=.085,right=.97,top=.658,bottom=.195,wspace=.19)
    header(fig,"Excess entropy appears even without a magnetic field",
           "Nearest 128 cell IDs   •   before and after the analytic crossing, then two spacings of front travel",
           "O = original offsets, Q = quieter start. Whiskers span three tiles. The dots also include signed advection.",
           [Patch(facecolor=GAS,label="Gas residual"),Patch(facecolor=HEAT,label="Magnetic heat"),
            Line2D([],[],ls="",marker="o",color=INK,label="Measured L"),
            Line2D([],[],ls="--",color=GREY,label="Exact jump")])
    for ax,branch in zip(axes,BRANCHES):
        panel(ax,TITLES[branch])
        for i,event in enumerate(PHASES):
            for mode,offset,letter in zip(MODES,[-.216,.216],"OQ"):
                x=i*1.24+offset
                rows=[stats[branch,mode,seed,.5,event] for seed in SEEDS]
                require(all(p["count"]==128 for p in rows),"missing crossing")
                g=mean(q["native_gas"] for q in rows)
                h=mean(q["heat"] for q in rows)
                ax.bar(x,g,.37,color=GAS)
                ax.bar(x,h,.37,bottom=g,color=HEAT)
                ax.text(x,.024,letter,ha="center",weight="bold",color="white",fontsize=11.3)
                total=[q["log_k"] for q in rows]
                ax.plot([x,x],[min(total),max(total)],lw=1.8,color=INK,marker="_",zorder=4)
                ax.plot(x,mean(total),ls="",color=INK,marker="o",markersize=7,
                        markeredgecolor="white",markeredgewidth=1.1,zorder=3)
                ax.text(x,max(total)+.014,f"{mean(total):.3f}",ha="center",fontsize=10.6)
        ax.axhline(stats[branch,"flow",SEEDS[0],.5,"TWO"]["exact"],ls="--",lw=1.8,color=GREY,
                   path_effects=halo())
        ax.set(ylim=(0,.315),xlim=(-.6,3.08),xticks=[0,1.24,2.48],
               xticklabels=["Before","After","Two spacings"])
    axes[0].set_ylabel("L = ln(K / K₀)")
    return fig


def halo():
    from matplotlib.patheffects import Stroke,Normal
    return [Stroke(linewidth=3.6,foreground="white"),Normal()]


def positions(stats):
    fig,axes=plt.subplots(2,2,figsize=(11.3,8.75))
    fig.subplots_adjust(left=.09,right=.967,top=.72,bottom=.118,wspace=.19,hspace=.455)
    items=[("native_gas",GAS,"o","Gas residual"),("heat",HEAT,"^","Magnetic heat"),
           ("native_advection",ADVECT,"s","Advection")]
    header(fig,"Advection matters more in the next pair of columns",
           "Signed contributions to ln(K / K₀) after two spacings of shock travel   •   N = 96   •   three tiles",
           "Horizontal axis gives nominal initial distance from the midplane in spacings. Seven outer IDs remain upstream.",
           [Line2D([],[],color=c,marker=m,label=text,lw=2) for _,c,m,text in items]+
           [Line2D([],[],color=INK,marker="x",ls="",label="Gas, donor tracer")])
    for i,branch in enumerate(BRANCHES):
        for j,mode in enumerate(MODES):
            ax=axes[i,j]
            panel(ax,TITLES[branch]+"  /  "+MESH[mode])
            ax.axhline(0,color=GREY,lw=1)
            sets=[[stats[branch,mode,s,b,"TWO"] for s in SEEDS] for b in BANDS]
            for key,color,marker,label in items:
                if key=="heat" and branch=="gas":
                    continue
                groups=[[p[key] for p in samples] for samples in sets]
                y=[mean(v) for v in groups]
                limits=[[v-min(t) for v,t in zip(y,groups)],[max(t)-v for v,t in zip(y,groups)]]
                ax.errorbar(BANDS,y,yerr=limits,marker=marker,color=color,capsize=4,lw=2,
                            markerfacecolor="white",markeredgewidth=1.6,markersize=7)
            donor=[mean(p["donor_gas"] for p in sample) for sample in sets]
            ax.plot(BANDS,donor,ls="",marker="x",markersize=6.5,color=INK,markeredgewidth=1.5)
            ax.set(xticks=BANDS,yticks=[0,.075,.15,.225,.3],xlim=(.25,3.75),ylim=(-.022,.31))
    return fig


def averages(rows):
    fig,axes=plt.subplots(1,2,figsize=(11.6,6.65))
    fig.subplots_adjust(left=.095,right=.97,top=.67,bottom=.18,wspace=.19)
    header(fig,"After two spacings, all nearest cells exceed the pressure bound",
           "Pressure relative to the maximum from averaging exact planar states at the observed density",
           "Each marker averages 384 samples. Whiskers cover every cell in all three tiles. Labels count samples above the bound.",
           [Line2D([],[],color=c,marker=k,ls="",markersize=7,label=MESH[m].capitalize())
            for m,k,c in zip(MODES,"os",(GAS,ADVECT))])
    groups={(q["branch"],q["mode"],q["phase"]):q for q in bounds(rows)}
    for ax,branch in zip(axes,BRANCHES):
        panel(ax,TITLES[branch])
        ax.axhline(0,color=INK,lw=1.5)
        for i,event in enumerate(PHASES):
            for mode,offset,marker,color in zip(MODES,[-.17,.17],"os",(GAS,ADVECT)):
                q=groups[branch,mode,event]
                require(q["within"]==384, "complete density sample")
                x=i+offset
                y,low,high=[100*q[key] for key in ("average","low","high")]
                ax.errorbar(x,y,yerr=[[y-low],[high-y]],marker=marker,color=color,
                            lw=2.2,markersize=8,capsize=6,capthick=2.2)
                tag = 1. if -2.5 < high+1.6 < .65 else high+1.6
                ax.text(x,tag,str(q["above"]),ha="center",color=color,weight="bold")
        ax.set(ylim=(-20,18),xlim=(-.5,2.5),xticks=[0,1,2],yticks=range(-20,16,5),
               xticklabels=["Before","After","Two spacings"])
    axes[0].set_ylabel("Pressure above bound (%)")
    return fig


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("directory",type=Path)
    folder=args.parse_args().directory
    folder.mkdir(exist_ok=True,parents=True)
    rows=verify()
    stats=groups(rows)
    for name,plot,data in (("crossing",compare,stats),("columns",positions,stats),
                           ("averages",averages,rows)):
        figure=plot(data)
        figure.savefig(folder/(name+".png"),dpi=165)
        plt.close(figure)
