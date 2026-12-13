"""Static spatial profiles at a common epoch of the 384-step Drift runs."""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from review_infall import BASE, DRIFT, join, require, rows_of, sha, stage
from review_spatial import CASES, ROOT, STUDY


def samples():
    receipts=json.loads((ROOT/'heat.json').read_bytes())['archives']
    for n,study,key in [(16,DRIFT,'16-384'),(32,STUDY,'drift-384')]:
        root=BASE/study.source[:10]
        raw=(root/(study.name+'.json.gz')).read_bytes()
        require(sha(raw)==receipts[study.name]['sha256'],'archive')
        data=json.loads(gzip.decompress(raw))
        case=data['cases'][key]
        for phase in ('stop','finish'):
            if n==16:
                stage(case,phase,3,data['binary'])
            else:
                stage(case,phase,2,data['binary'],CASES)
        parts=case['csv']
        rows=rows_of(join(parts['stop'],parts['finish']))
        require(len(rows)==385 and rows[-1]['a']==.625,'both histories must reach the endpoint')
        def vals(key):
            return np.array([rows[-1][f'{key}_{i}'] for i in range(n)])
        density=vals('rho')/rows[0]['gas_mass']
        k=vals('entropy')/rows[0]['entropy_0']
        report=json.loads((root/(study.name+'-summary.json')).read_bytes())['runs'][key]['finish']['sheet']
        require(abs(density.max()-report['final_peak'])<1.e-10 and
                abs(k[n//2-1:n//2+1].mean()-report['final_entropy_ratio'])<1.e-10,'profile')
        yield n,density,k,vals('q'),vals('dm_x'),vals('dm_q')


def main():
    ink,muted,grid = '#172D43','#466179','#D5DFE6'
    plt.rcParams.update({'text.color':ink,'font.size':11,'axes.labelcolor':ink,
        'xtick.color':muted,'ytick.color':muted,'axes.spines.right':False,
        'axes.spines.top':False,'axes.edgecolor':grid,'axes.titleweight':'bold'})
    fig,axes = plt.subplots(2,2,figsize=(11.6,8.0))
    fig.subplots_adjust(left=.085,right=.963,bottom=.175,top=.81,wspace=.22,hspace=.41)
    fig.text(.085,.927,'Gas and dark matter after the first crossing',fontsize=20,weight='bold')
    fig.text(.085,.873,'Fixed 3D cells   /   Plane-symmetric gravity   /   Drift   /   ε = 1/16   /   a = 0.625',
             color=muted)
    labels=['Gas density / mean','Gas entropy proxy  K / K₀',
            'Gas velocity  q','Dark matter velocity  q   ·   central region']
    for i,ax in enumerate(axes.flat):
        ax.set_title(labels[i],loc='left',pad=10,fontsize=12)
        ax.tick_params(length=0,pad=5)
        ax.grid(axis='y',color=grid,linewidth=.7)
        ax.set_axisbelow(True)
        if i==3:
            ax.set_xlim(.38,.62)
            ax.set_xticks(np.arange(.4,.61,.05))
        else:
            ax.set_xlim(0,1)
            ax.set_xticks(np.arange(0,1.01,.2))
        if i==1:
            ax.axhline(1,lw=1,color=muted)
        if i>=2:
            ax.axhline(0,lw=1,color=muted)
            ax.set_xlabel('Comoving position  x / L',labelpad=7)
    legends=[]
    for n,density,k,q,x,v in samples():
        color,style,marker=('#B34C2B','--','s') if n==16 else ('#007477','-','o')
        edges=np.linspace(0,1,n+1)
        for ax,field in zip(axes.flat,[density,k,q]):
            ax.stairs(field,edges,baseline=None,lw=2.2,color=color,ls=style)
        # Keep the original label order. Only draw individual particles
        # inside the central region, without interpolating across a fold.
        axes[1,1].scatter(x,v,s=66 if n==16 else 19,marker=marker,
                          facecolors='none' if n==16 else color,edgecolors=color,lw=1.6)
        legends.append(plt.Line2D([0],[0],ls=style,color=color,lw=2.2,marker=marker,
                       markerfacecolor='none' if n==16 else color,
                       label=f'{n}³ gas cells  +  {n}³ particles'))
    for ax in axes[0]:
        ax.set_ylim(bottom=0)
    for ax in axes[1]:
        ax.set_ylim(-.21,.21)
    fig.legend(handles=legends,loc='lower center',bbox_to_anchor=(.51,.055),
               frameon=False,ncol=2,handlelength=3,columnspacing=2.6)
    fig.text(.085,.024,'Steps show gas plane averages. Each point represents a dark matter layer.  q = a × peculiar velocity in box units.',
             color=muted,fontsize=10)
    path=Path(__file__).resolve().parents[4]/'docs/images/c2_coupled_20261213/spatial.png'
    fig.savefig(path,dpi=145)
    plt.close(fig)


if __name__ == '__main__':
    main()
