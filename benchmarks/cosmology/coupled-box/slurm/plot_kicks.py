"""Static project figure of the energy split on the accepted C2 trajectories."""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from kicks import histories, require
from review_kicks import STORE, audit, field, interval, unpack


def traces():
    def read(stem):
        return json.loads(gzip.decompress((STORE/(stem+'.json.gz')).read_bytes()))
    record = read('kicks')
    summary = json.loads((STORE/'kicks-summary.json').read_bytes())
    require(audit(record)==summary,'source history mismatch')
    archive = unpack(record,read('layers'))
    for name,n,_,rows in histories(STORE):
        data = [next(archive) for row in rows]
        if not (name.startswith('face-') and name.endswith('-192')):
            continue
        key = summary['runs'][name]['early']
        plane = key['plane']
        hydro = 0.
        source = 0.
        curve = []
        for j,r in enumerate(rows):
            y,_ = field(name,n,rows,j,data[j])
            if j==0:
                initial = y['k'][plane]
            else:
                changes,_,_ = interval(n,x,y,r,True)
                hydro += changes[plane]['hydro']/initial
                source += changes[plane]['source']/initial
            ratio = y['k'][plane]/initial
            require(abs(1+hydro+source-ratio)<1e-10,'budget')
            curve.append((r['a'],ratio,1+hydro))
            x=y
        require(curve[key['step']][1]==key['ratio'],'early snapshot')
        yield n,plane,key['step'],np.array(curve).T


def main():
    ink,muted,grid = '#172D43','#466179','#D5DFE6'
    teal,rust = '#007970','#AF462B'
    plt.rcParams.update({'text.color':ink,'font.size':11,'axes.labelcolor':ink,
        'xtick.color':muted,'ytick.color':muted,'axes.spines.right':False,
        'axes.spines.top':False,'axes.edgecolor':grid,'axes.titleweight':'bold'})
    fig,axes = plt.subplots(1,2,figsize=(11.2,5.5),sharey=True)
    fig.subplots_adjust(left=.085,right=.97,bottom=.225,top=.75,wspace=.10)
    fig.text(.085,.916,'Where the gas loses pressure during infall',fontsize=20,weight='bold')
    fig.text(.085,.852,'Fixed 3D cells   /   Experimental face work   /   ε = 1/16   /   $K = p / \\rho^{5/3}$',color=muted)
    for ax,(n,plane,early,(a,k,transport)) in zip(axes,sorted(traces())):
        ax.set_title(f'{n}³ per species     ·     plane {plane}',loc='left',pad=10,fontsize=12)
        ax.set_xlim(.249,.455)
        ax.set_ylim(-.045,1.32)
        ax.set_xticks(np.arange(.25,.451,.05))
        ax.set_yticks(np.arange(0,1.26,.25))
        ax.tick_params(length=0,pad=6)
        ax.grid(axis='y',color=grid,linewidth=.65)
        ax.set_axisbelow(True)
        ax.axhline(0,color=ink,lw=.7)
        area=ax.fill_between(a,k,transport,color='#F2BEA9',alpha=.47,label='Loss from gravity work')
        line,=ax.plot(a,k,c=rust,lw=2.6,label='Measured K / K₀')
        flow,=ax.plot(a,transport,c=teal,lw=2.2,ls='--',label='1 + gas transport contribution')
        ax.scatter(a[early],k[early],s=38,c=rust,zorder=4)
        ax.annotate(f'{k[early]:.3f}',(a[early],k[early]),xytext=(-7,-18),
                    textcoords='offset points',ha='right',color=rust,weight='bold')
        ax.scatter(a[-1],k[-1],s=38,c=rust,marker='s',zorder=4)
        ax.annotate(f'Last accepted\na = {a[-1]:.4f}',(a[-1],k[-1]),
                    xytext=(-78,12),textcoords='offset points',ha='right',color=muted,fontsize=9.5)
        ax.set_xlabel('Scale factor  a',labelpad=8)
    axes[0].set_ylabel('Relative to initial K',labelpad=10)
    fig.legend(handles=[line,flow,area],ncol=3,loc='lower center',bbox_to_anchor=(.51,.018),
               frameon=False,handlelength=2.5,columnspacing=2.)
    dest=Path(__file__).resolve().parents[4]/'docs/images/c2_coupled_20261213/kicks.png'
    fig.savefig(dest,dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    main()
