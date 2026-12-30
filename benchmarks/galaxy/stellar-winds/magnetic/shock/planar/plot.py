"""Show all measured startup tracks and their signed energy budgets."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from diagnose import BANDS,CASES,MODES,SEEDS,budget,groups,verify

INK="#142e43"
GREY="#455d70"
GRID="#dce6ee"
STYLE={
    "original":("#235787","-","Centroid"),
    "average":("#b34a1c","--","Exact averages"),
    "mirror":("#00776a","-","Mirrored sites"),
    "impulse":("#754c99",":","Mirrored, exact first pressure"),
}
TITLE={"flow":"Original offsets","quiet":"Reduced offsets"}
plt.rcParams.update({"font.size":11,"text.color":INK,"xtick.color":GREY,
                     "ytick.color":GREY,"axes.labelcolor":GREY})


def header(fig,title,subtitle,note,handles):
    fig.text(.055,.927,title,fontsize=20.5,weight="bold")
    fig.text(.055,.87,subtitle,fontsize=11.8,color=GREY)
    fig.legend(handles=handles,loc="upper left",ncol=len(handles),frameon=False,
               bbox_to_anchor=(.044,.845),handlelength=2.2,columnspacing=1.45)
    fig.text(.055,.027,note,fontsize=10.4,color=GREY)


def panel(ax,title):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color=GRID)
    ax.tick_params(length=0,pad=5)
    ax.set_title(title,loc="left",weight="bold",fontsize=13.1,color=INK,pad=9)


def trajectory(rows):
    fig,axes=plt.subplots(2,2,figsize=(11.6,8.75),sharex=True,sharey="row")
    fig.subplots_adjust(left=.085,right=.97,top=.72,bottom=.14,wspace=.10,hspace=.35)
    header(fig,"Error against exact averages on the moving cells",
           "Nearest pair of columns   •   128 original labels per run   •   each line follows one tile",
           "L = ln(K / K reference). Panels in each row share a scale. Points follow the accepted gas clock through two spacings.",
           [Line2D([],[],color=c,ls=ls,label=t,lw=2.2) for c,ls,t in STYLE.values()])
    for j,mode in enumerate(MODES):
        for i,(metric,text) in enumerate((("mae","mean absolute L error"),("density","density bias (%)"))):
            ax=axes[i,j]
            panel(ax,TITLE[mode]+"  /  "+text)
            ax.axhline(0,color=GREY,lw=.9)
            for variant in CASES:
                color,style,label=STYLE[variant]
                for seed in SEEDS:
                    row=rows[variant,mode,seed]
                    x=[0.]
                    y=[groups(row,.5,"ZERO")[metric]]
                    for point in row.steps:
                        x.append(point["travel"])
                        y.append(point["bands"][.5][metric])
                        if x[-1]>=2.:break
                    factor=100 if metric=="density" else 1
                    ax.plot(x,[factor*v for v in y],color=color,ls=style,lw=1.7,alpha=.81)
            ax.set(xticks=[0,.5,1,1.5,2],xlim=(-.05,2.14))
            if i:ax.set_xlabel("Shock travel in initial spacings")
    return fig


def endpoints(rows):
    fig,axes=plt.subplots(1,2,figsize=(11.6,6.65),sharey=True)
    fig.subplots_adjust(left=.09,right=.96,top=.67,bottom=.18,wspace=.10)
    header(fig,"Where the remaining entropy error sits",
           "Mean absolute L error after two spacings of shock travel   •   mean and range across the three tiles",
           "Horizontal axis gives nominal absolute distance from the midplane before adding the site offsets, in units of h.",
           [Patch(facecolor=c,label=t) for c,ls,t in STYLE.values()])
    for ax,mode in zip(axes,MODES):
        panel(ax,TITLE[mode])
        for i,variant in enumerate(CASES):
            for band in BANDS:
                vals=[groups(rows[variant,mode,s],band,"TWO")["mae"] for s in SEEDS]
                x=band+.20*(i-1.5)
                ax.bar(x,mean(vals),width=.184,color=STYLE[variant][0])
                ax.plot([x,x],[min(vals),max(vals)],color=INK,marker="_",lw=1.6)
        ax.set(xticks=BANDS)
    return fig


def balances(rows):
    fig,axes=plt.subplots(1,2,figsize=(11.6,7.2),sharey=True)
    fig.subplots_adjust(left=.18,right=.967,top=.69,bottom=.18,wspace=.10)
    colors=("#235787","#008071")
    header(fig,"The mass deficit comes mainly from the face updates",
           "Signed error contributions after two spacings   •   centroid starts, 128 nearest labels, three tiles",
           "Each bar uses a nominal cell volume. The time integration term compares exact endpoint face rates with the exact change.",
           [Patch(facecolor=c,label=TITLE[m]) for c,m in zip(colors,MODES)])
    stages=["initial","old","new","slip","integration","between","final"]
    labels=["At input","Old faces","New faces","Volume correction","Time integration","Between steps","Accumulated error"]
    for ax,k,title in zip(axes,("mass","thermal"),("Mass","Thermal energy")):
        panel(ax,title)
        ax.grid(axis="y",visible=False)
        ax.grid(axis="x",color=GRID)
        ax.axvline(0,color=GREY,lw=1)
        ax.axhline(.5,color=GREY,lw=1)
        for mode,dy,color in zip(MODES,(.18,-.18),colors):
            values=[budget(rows["original",mode,s],.5,"TWO") for s in SEEDS]
            for i,stage in enumerate(stages):
                vals=[v[stage][k] for v in values]
                y=len(labels)-1-i+dy
                ax.barh(y,mean(vals),height=.325,color=color)
                ax.plot([min(vals),max(vals)],[y,y],color=INK,marker="|",lw=1.1)
        ax.set(yticks=list(reversed(range(len(labels)))),yticklabels=labels,
               xticks=[-.08,-.04,0,.04],xlim=(-.094,.068),ylim=(-.59,6.6),
               xlabel="Signed contribution / h³")
    return fig


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    folder=parser.parse_args().directory
    folder.mkdir(exist_ok=True,parents=True)
    data=verify()
    for draw in (trajectory,endpoints,balances):
        plot=draw(data)
        plot.savefig(folder/(draw.__name__+".png"),dpi=165)
        plt.close(plot)
