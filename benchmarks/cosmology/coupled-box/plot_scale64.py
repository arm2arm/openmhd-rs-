"""Replot measured 64³ growth controls and verify their endpoint errors."""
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
STORE = ROOT/'tests/reference/c2_coupled_box/7e65652123'
REPORT = json.loads((STORE/'scale64.json').read_bytes())
SERIES = json.loads(gzip.decompress((STORE/'scale64.csv.json.gz').read_bytes()))
CASES = [('eps32-n64','1/32  ·  8 steps','#285DA0','o'),
         ('eps32-n64-half','1/32  ·  16 steps','#925739','s'),
         ('eps64-n64','1/64  ·  8 steps','#007D76','^')]


def measurements(key):
    r = REPORT['runs'][key]
    text = SERIES[key]
    if not REPORT['passed'] or hashlib.sha256(text.encode()).hexdigest() != r['steps_sha256']:
        raise ValueError('unverified run')
    rows = list(csv.DictReader(text.splitlines()))
    def column(k):
        return np.array([float(row[k]) for row in rows])
    amplitude = np.stack([np.hypot(column(k+'_cos'),column(k+'_sin')) for k in ('gas','dm')])
    growth = amplitude/amplitude[:, :1]
    a = column('a')
    error = growth[:, -1]/r['target']-1
    np.testing.assert_allclose(error,r['signed_error'],atol=2e-15,rtol=0.)
    return a,100*(growth[0]*a[0]/a-1),100*error


def plot():
    ink, gray = '#162F44','#475E73'
    fig,(left,right) = plt.subplots(1,2,figsize=(11.8,4.7),gridspec_kw={'width_ratios':[1.1,1.]})
    fig.subplots_adjust(left=.085,right=.97,top=.712,bottom=.245,wspace=.50)
    fig.text(.028,.899,'64³ gas cells and 64³ dark matter particles',weight='bold',color=ink,fontsize=19)
    fig.text(.03,.817,'REANA   /   fixed comoving grid   /   128³ particle mesh   /   one growing density wave   /   16% gas',
             color=gray,fontsize=10.6)
    for ax,title in zip((left,right),('Gas growth relative to the cold law (%)',
                                     'Final error against two-fluid theory (%)')):
        ax.set_title(title,weight='bold',loc='left',fontsize=11.8,color=ink,pad=12)
        ax.tick_params(length=0,pad=6,colors=gray,labelsize=9.6)
        ax.spines[:].set_visible(False)
    left.grid(axis='y',color='#DDE4E7')
    left.set_xticks([.25,.265,.28,.295,.3125],['0.250','0.265','0.280','0.295','0.3125'])
    left.set_xlabel('Scale factor  a',color=gray,labelpad=7)
    left.set_ylim(-.042,.002)
    right.axvline(0,color='#9CADBA',lw=.8)
    right.set_yticks([0,1,2],[c[1] for c in CASES])
    right.set_xlim(-.047,.001)
    right.set_ylim(2.42,-.57)
    right.set_xticks([-.04,-.03,-.02,-.01,0])
    right.set_xlabel('Relative error (%)',color=gray,labelpad=7)
    for i,(key,label,color,marker) in enumerate(CASES):
        a,cold,errors = measurements(key)
        left.plot(a,cold,marker=marker,ms=4,lw=1.6,color=color,label=label)
        for k,(err,kind,c) in enumerate(zip(errors,['Gas','Dark matter'],['#285DA0','#B75C32'])):
            y = i+(k-.5)*.337
            right.barh(y,err,.285,color=c,label=kind if not i else None)
            right.text(err-.00065,y,f'{err:.4f}',ha='right',va='center',color=ink,fontsize=8.7)
    for ax,cols in [(left,3),(right,2)]:
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.257),frameon=False,ncol=cols,
                  labelcolor=ink,fontsize=9.2,handlelength=1.45,columnspacing=1.3)
    fig.text(.031,.024,'Fractions give the softening length in box units. The cold law assumes growth proportional to a. The two-fluid reference includes gas pressure.',
             color=gray,fontsize=9.1)
    fig.savefig(ROOT/'docs/images/c2_coupled_20261213/scale64.png',dpi=140)


if __name__ == '__main__':
    plot()
