"""Replot the recorded 384-step attempts, ending each at its last accepted state."""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from review_infall import BASE, DRIFT, LINEAR, join, require, rows_of, stage


def histories(study):
    root = BASE/study.source[:10]
    packet = json.loads(gzip.decompress((root/(study.name+'.json.gz')).read_bytes()))
    report = json.loads((root/(study.name+'-summary.json')).read_bytes())
    require(packet['source']==study.source==report['source'] and
            packet['binary']==report['binary'],'unverified history')
    for n in (8,16):
        key = f'{n}-384'
        case = packet['cases'][key]
        for phase in ('stop','finish'):
            stage(case,phase,2 if n==8 else 3,packet['binary'])
        parts = case['csv']
        text = parts['stop']
        if 'finish' in parts and rows_of(parts['finish']):
            text = join(text,parts['finish'])
        rows = rows_of(text)
        def array(field):
            return np.array([[r[f'{field}_{j}'] for j in range(n)] for r in rows])
        a = np.array([r['a'] for r in rows])
        rho,pressure,k = map(array,('rho','pressure','entropy'))
        require(np.allclose(pressure/rho**(5/3),k,rtol=1.e-11,atol=0.),'symmetry')
        peak = rho.max(axis=1)/rho[0].mean()
        ratio = pressure.sum(axis=1)/(k[0].min()*(rho**(5/3)).sum(axis=1))
        bound = report['runs'][key]['thermal_bound']
        require(abs(ratio[-1]-bound['last_ratio'])<1e-12 and
                bound['last_step']==len(rows)-1,'last accepted state')
        yield n,a,peak,ratio,rows[-1]['step']==384


def main():
    ink,muted,grid = '#172D43','#466179','#D5DFE6'
    plt.rcParams.update({'text.color':ink,'font.size':11,'axes.labelcolor':ink,
        'xtick.color':muted,'ytick.color':muted,'axes.spines.right':False,
        'axes.spines.top':False,'axes.edgecolor':grid,'axes.titleweight':'bold'})
    fig,axes = plt.subplots(2,2,figsize=(11.4,7.3),sharex=True,sharey='row')
    fig.subplots_adjust(left=.095,right=.955,bottom=.18,top=.81,wspace=.10,hspace=.145)
    fig.text(.095,.931,'Gas compression and heating during first crossing',fontsize=19,weight='bold')
    fig.text(.095,.878,'Fixed 3D cells   /   Plane-symmetric gravity   /   ε = 1/16   /   384 scheduled steps',
             color=muted)
    legends=[]
    for study,color,style,name in [(DRIFT,'#B54C2D','-','Drift'),(LINEAR,'#006B78','--','Limited linear')]:
        for col,(n,a,peak,ratio,complete) in enumerate(histories(study)):
            axes[0,col].set_title(f'{n}³ gas cells  +  {n}³ particles',loc='left',pad=10,fontsize=12)
            for i,y in enumerate([peak,ratio]):
                ax=axes[i,col]
                line,=ax.plot(a,y,c=color,lw=2.3,ls=style,label=name)
                ax.scatter(a[-1],y[-1],c=color,s=37 if complete else 70,zorder=4,marker='o' if complete else 'X')
                if i==0 and col==0:
                    legends.append(line)
    for col in range(2):
        axes[1,col].axhline(1,lw=1.3,color=muted,zorder=1)
        axes[1,col].set_xlabel('Scale factor  a',labelpad=7)
        for ax in axes[:,col]:
            ax.set_xlim(.245,.636)
            ax.set_xticks(np.arange(.25,.626,.05))
            ax.grid(axis='y',color=grid,linewidth=.65)
            ax.tick_params(length=0,pad=6)
            ax.set_axisbelow(True)
    axes[0,0].set_ylabel('Peak density / mean',labelpad=12)
    axes[1,0].set_ylabel('Thermal / adiabatic energy',labelpad=12)
    axes[1,0].set_ylim(bottom=0)
    for marker,name in [('X','Last state before stop'),('o','Reached a = 0.625')]:
        legends.append(plt.Line2D([0],[0],ls='none',marker=marker,ms=7,color=muted,label=name))
    fig.legend(handles=legends,loc='lower center',bbox_to_anchor=(.51,.055),
               frameon=False,ncol=4,handlelength=2.4,columnspacing=1.4)
    fig.text(.095,.025,'A ratio below one means the gas has too little heat to retain its initial entropy at the measured densities.',
             color=muted,fontsize=10)
    path=Path(__file__).resolve().parents[4]/'docs/images/c2_coupled_20261213/infall.png'
    fig.savefig(path,dpi=145)
    plt.close(fig)


if __name__ == '__main__':
    main()
