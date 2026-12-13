"""Replot the signed sheet separation and gas response from the published CSVs."""
import csv
import gzip
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
STORE = ROOT / 'tests/reference/c2_coupled_box/7e65652123'
REPORT = json.loads((STORE/'crossing.json').read_bytes())
SERIES = json.loads(gzip.decompress((STORE/'crossing.csv.json.gz').read_bytes()))


def load(n):
    key = f'sheet-{n}-384'
    text = SERIES[key]
    rec = REPORT['runs'][key]
    if not REPORT['passed'] or hashlib.sha256(text.encode()).hexdigest() != rec['steps_sha256']:
        raise ValueError('unverified trajectory')
    rows = list(csv.DictReader(text.splitlines()))
    def column(k):
        return np.array([float(r[k]) for r in rows])
    mid = n // 2
    a = column('a')
    gap = column(f'dm_x_{mid+1}') - column(f'dm_x_{mid-1}')
    peak = np.maximum.reduce([column(f'rho_{i}') for i in range(n)]) / (.16*3/(8*np.pi))
    central = (column(f'entropy_{mid-1}') + column(f'entropy_{mid}'))/2
    ratio = central/central[0]
    i = np.flatnonzero((gap[:-1] > 0) & (gap[1:] <= 0))[0]
    fold = a[i] + (a[i+1]-a[i])*gap[i]/(gap[i]-gap[i+1])
    target = rec['sheet']
    np.testing.assert_allclose([fold,peak[-1],ratio[-1]],
        [target['first_reversal'],target['final_peak'],target['final_entropy_ratio']],rtol=1e-13)
    return a, gap/gap[0], peak, ratio, fold


def plot():
    ink, gray = '#182F44', '#485F73'
    colors = ['#B35820','#006C87']
    fig, axes = plt.subplots(1,3,figsize=(12.2,4.35))
    fig.subplots_adjust(left=.055,right=.977,top=.712,bottom=.238,wspace=.265)
    fig.text(.028,.90,'Dark matter crosses the centre while gas collects in the sheet',
             fontsize=18,weight='bold',color=ink)
    fig.text(.03,.816,'REANA   /   3D periodic infall   /   384 shared steps   /   fixed gas grid   /   velocity work',
             fontsize=10.4,color=gray)
    titles = ['Signed particle gap / initial gap', 'Peak gas density / mean', 'Central entropy proxy / initial']
    for ax, title in zip(axes,titles):
        ax.set_title(title, loc='left', fontsize=11,weight='bold',color=ink,pad=10)
        ax.axvline(.4,color='#788996',lw=1,ls=':')
        ax.set_xlim(.25,.625)
        ax.set_xticks([.25,.3,.4,.5,.6])
        ax.tick_params(length=0, pad=5, labelsize=9, colors=gray)
        ax.set_xlabel('Scale factor  a',color=gray,fontsize=9.6,labelpad=7)
        ax.grid(axis='y',color='#DDE4E7',lw=.8)
        ax.spines[:].set_visible(False)
    axes[0].axhline(0,color=gray,lw=.8)
    for n,color,ls in zip([8,16],colors,['--','-']):
        a, gap, peak, ratio, fold = load(n)
        for ax, data in zip(axes,[gap,peak,ratio]):
            ax.plot(a,data,ls=ls,color=color,lw=2.2,label=f'{n}³ per species')
        axes[0].scatter([fold],[0],s=38,c=color,zorder=3)
        axes[0].annotate(f'{fold:.3f}',(fold,0),xytext=((-6,-25) if n==16 else (6,9)),
                         textcoords='offset points',ha='center',color=color,fontsize=9)
    axes[0].set_ylim(-.6,1.08)
    axes[1].set_ylim(1.45,5.1)
    axes[2].set_ylim(.7,6.6)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='lower left',frameon=False,ncol=2,
               bbox_to_anchor=(.021,.014),labelcolor=ink,fontsize=10)
    fig.text(.39,.052,'Dots mark layer reversal. The vertical line marks the cold continuum fold at a = 0.4.',
             fontsize=9.3,color=gray)
    dest = ROOT/'docs/images/c2_coupled_20261213'
    dest.mkdir(exist_ok=True)
    fig.savefig(dest/'sheet.png',dpi=138)


if __name__ == '__main__':
    plot()
