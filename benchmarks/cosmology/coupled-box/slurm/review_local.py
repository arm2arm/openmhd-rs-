"""Decompose the measured plane entropy histories using periodic Fourier sums.

Read the active, integrated-layer calculations only. No time evolution or
replacement force is used. The smooth field comes from all recorded masses.
"""
import gzip
import json
import math
import sys

import numpy as np

from review_infall import BASE, DRIFT, LINEAR, join, require, rows_of, sha
from review_spatial import ROOT, STUDY

GAMMA = 5/3


def spline_modes(k):
    # Radial mass of the normalised cubic spline in the Rust layer model.
    # Integrate each polynomial piece separately. Averaging the plane
    # wave over a spherical shell yields sinc(2*pi*k*radius).
    x,w=np.polynomial.legendre.leggauss(128)
    u=np.concatenate(((1+x)/4,(3+x)/4))
    weight=np.tile(w/4,2)*u*u*np.where(u<.5,32-192*u*u+192*u**3,64*(1-u)**3)
    require(abs(weight.sum()-1)<1e-12,'normalization')
    return np.sum(weight*np.sinc(2*(2.8/16)*np.outer(k,u)),axis=1)


def field(n,k,spline,mass,positions):
    # The mean mode vanishes. Paired positive and negative modes give
    # twice the real part. Source and target gas layers each contribute
    # a factor sinc(pi*k/N). DM and interfaces have point support in x.
    modes=2j*math.pi*k
    cell=np.exp(np.outer((np.arange(n)+.5)/n,modes))*np.sinc(k/n)
    edge=np.exp(np.outer((np.arange(n)+1)/n,modes))
    coeff=np.einsum('ti,ik->tk',mass,cell.conj())
    dm=.84*3/(8*math.pi*n)
    for x in positions.T:
        coeff+=dm*np.exp(np.outer(x,-modes))
    psi=-spline*coeff/(math.pi*k*k)
    energy=np.sum((psi*coeff.conj()).real,axis=1)
    def sample(basis):
        return 2*np.einsum('tk,ik->ti',psi,basis).real
    return energy,sample(cell),sample(edge)


def decompose(rows,n,k,spline):
    a=np.array([r['a'] for r in rows])
    def array(key):
        return np.array([[r[f'{key}_{i}'] for i in range(n)] for r in rows])
    rho,q,p,K,pos=map(array,('rho','q','pressure','entropy','dm_x'))
    mass=rho/n
    energy,volume,face=field(n,k,spline,mass,pos)
    def left(x):
        return np.roll(x,1,axis=1)
    g=n*(left(face)-face)
    mid=np.sqrt(a[1:]*a[:-1])
    before=2*(np.sqrt(mid)-np.sqrt(a[:-1]))
    after=2*(np.sqrt(a[1:])-np.sqrt(mid))
    first=before[:,None]*g[:-1]
    last=after[:,None]*g[1:]
    kinetic=(mass[:-1]*first*(q[:-1]+.5*first)+mass[1:]*last*(q[1:]-.5*last))
    def mean(v):
        return .5*(a[:-1,None]*v[:-1]+a[1:,None]*v[1:])
    v,f=mean(volume),mean(face)
    # Reflection fixes the integration constant at the periodic seam.
    J=np.cumsum(mass[:-1]-mass[1:],axis=1)
    work=left(J)*(left(f)-v)+J*(v-f)
    midpoint=.5*(left(J)+J)*(left(f)-f)
    curvature=(left(J)-J)*(.5*(left(f)+f)-v)
    scale=n*(GAMMA-1)/rho[1:]**GAMMA
    contribution=(work-kinetic)*scale
    pressure_before=p[1:]-n*(GAMMA-1)*(work-kinetic)
    require(pressure_before.min()>0,'invalid hydro state')
    hydro=pressure_before/rho[1:]**GAMMA-K[:-1]
    def cumulative(y):
        return np.vstack((np.zeros(n),np.cumsum(y,axis=0)))/K[0]
    change=dict(hydro=cumulative(hydro),gravity=cumulative(contribution),
                transport_minus_kicks=cumulative((midpoint-kinetic)*scale),
                curvature=cumulative(curvature*scale))
    def worst(x):
        return float(np.max(np.abs(x)))
    err=dict(binding=worst(energy-[r['layer_energy'] for r in rows]),
             seam=worst(J[:,[-1,n//2-1]]),
             transported=worst(np.sum(abs(J),axis=1)-[r['mass_transport'] for r in rows[1:]]),
             work=worst(work.sum(axis=1)-[r['gas_work'] for r in rows[1:]]),
             entropy=worst(1+change['hydro']+change['gravity']-K/K[0]),
             split=worst(change['gravity']-change['curvature']-change['transport_minus_kicks']))
    require(max(err.values())<1e-10,('history',err))
    return change,err


def review():
    out=dict(archives={},runs={})
    seals=json.loads((ROOT/'heat.json').read_bytes())['archives']
    k=np.arange(1,513)
    spline=spline_modes(k)
    for study in [DRIFT,LINEAR,STUDY]:
        raw=(BASE/study.source[:10]/(study.name+'.json.gz')).read_bytes()
        require(sha(raw)==seals[study.name]['sha256'],'archive')
        out['archives'][study.name]=sha(raw)
        for key,c in json.loads(gzip.decompress(raw))['cases'].items():
            first,count=key.split('-')
            n=32 if study==STUDY else int(first)
            policy=first if study==STUDY else ('drift' if study==DRIFT else 'linear')
            rows=rows_of(join(c['csv']['stop'],c['csv']['finish']))
            coarse,_=decompose(rows,n,k[:256],spline[:256])
            full,errors=decompose(rows,n,k,spline)
            delta=max(float(np.max(abs(full[name]-coarse[name]))) for name in full)
            require(delta<1e-7,('mode refinement',delta))
            K=np.array([[r[f'entropy_{i}'] for i in range(n)] for r in rows])
            ratio=K/K[0]
            j,i=map(int,np.unravel_index(np.argmin(ratio),ratio.shape))
            def sample(t,plane):
                return dict(step=t,plane=plane,a=rows[t]['a'],ratio=float(ratio[t,plane]),
                            **{name:float(v[t,plane]) for name,v in full.items()})
            out['runs'][f'{policy}-{n}-{count}']=dict(steps=len(rows)-1,errors=errors,
                mode_change=delta,minimum=sample(j,i),central_last=sample(len(rows)-1,n//2))
    return out


if __name__=='__main__':
    result=review()
    dest=ROOT/'local.json'
    if sys.argv[1:]==['--write']:
        dest.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
    else:
        def equal(a,b):
            if isinstance(a,dict):
                return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
            if isinstance(a,float):
                return math.isclose(a,b,abs_tol=1.e-10,rel_tol=1.e-10)
            return a==b
        require(not sys.argv[1:] and equal(result,json.loads(dest.read_bytes())),'result changed')
    print('Accepted intervals reviewed',sum(r['steps'] for r in result['runs'].values()))
    for key,r in result['runs'].items():
        if key.endswith('-384'):
            print(key,r['minimum'])
