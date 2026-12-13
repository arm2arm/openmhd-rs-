"""Work allocation on the first recorded update. Never change a solver state."""
import gzip
import json
import math
import sys

import numpy as np

from review_local import (BASE, DRIFT, GAMMA, LINEAR, ROOT, STUDY, field, require,
                          rows_of, sha, spline_modes)


def fraction(minimum,start,end):
    # For every plane, a + x*(b-a) >= minimum, with 0 <= x <= 1.
    lower,upper=0.,1.
    for target,a,b in zip(minimum,start,end):
        if b>a:
            lower=max(lower,(target-a)/(b-a))
        elif b<a:
            upper=min(upper,(target-a)/(b-a))
        elif a<target:
            return dict(feasible=False,constant_violation=True)
    return dict(feasible=bool(lower<=upper),lower=float(lower),upper=float(upper))


def intervals(minimum,total,measured):
    # x[i] is work credited to the left cell from the face on its right.
    # This cell also gets total[i-1]-x[i-1]. Reflection fixes the work
    # at both ends of each half. Propagate the smallest admissible x[i].
    n=len(total)
    def solve(radius):
        low=np.minimum(0.,total)
        high=np.maximum(0.,total)
        if radius is not None:
            low=np.maximum(low,measured-radius*abs(total))
            high=np.minimum(high,measured+radius*abs(total))
        for begin in (0,n//2):
            previous=0.
            for i in range(begin,begin+n//2):
                low[i]=max(low[i],minimum[i]-total[i-1]+previous)
                if low[i]>high[i]:
                    return None
                previous=low[i]
        # Verify the witness directly and in both reflection-related halves.
        require(np.min(low+np.roll(total-low,1)-minimum)>-1e-20,'work inequality')
        return low
    if solve(None) is None:
        return dict(feasible=False)
    if solve(0.) is not None:
        return dict(feasible=True,minimum_max_change=0.)
    # Dimensionless change relative to the absolute total face work.
    a,b=0.,1.
    while solve(b) is None:
        b*=2
        require(b<1e6,'unbounded allocation radius')
    for _ in range(50):
        mid=(a+b)/2
        if solve(mid) is None:
            a=mid
        else:
            b=mid
    return dict(feasible=True,minimum_max_change=b)


def verify_lp(minimum,total,measured,reference):
    """Check the directional recurrence with simultaneous inequalities."""
    from scipy.optimize import linprog
    n=len(total)
    # Solve for fractions of total work instead of small absolute energies.
    # Zero-work faces do not constrain the radius.
    use=np.flatnonzero(total!=0)
    identity=np.eye(n)
    flux=(identity-np.roll(identity,1,axis=0))*total
    scale=max(abs(total))
    lhs=np.column_stack((-flux[:,use]/scale,np.zeros(n)))
    rhs=(np.roll(total,1)-minimum)/scale
    target=measured[use]/total[use]
    bounds=np.column_stack((np.eye(len(use)),-np.ones(len(use))))
    lower=bounds.copy()
    lower[:,:-1]*=-1.
    result=linprog(np.r_[np.zeros(len(use)),1.],A_ub=np.vstack((lhs,bounds,lower)),
                   b_ub=np.concatenate((rhs,target,-target)),bounds=[(0.,1.)]*len(use)+[(0.,None)],
                   method='highs',options={'primal_feasibility_tolerance':1e-10,
                                          'dual_feasibility_tolerance':1e-10})
    require(result.status in (0,2) and bool(result.success)==reference['feasible'],'LP feasibility')
    if result.success:
        require(abs(result.fun-reference['minimum_max_change'])<1e-8,'LP allocation distance')


def check(rows,n,k,spline,verify=False):
    a=np.array([r['a'] for r in rows])
    def series(key):
        return np.array([[r[f'{key}_{i}'] for i in range(n)] for r in rows])
    mass=series('rho')/n
    _,volume,face=field(n,k,spline,mass,series('dm_x'))
    def mean(x):
        return .5*(a[0]*x[0]+a[1]*x[1])
    v,f=mean(volume),mean(face)
    J=np.cumsum(mass[0]-mass[1])
    require(max(abs(J[-1]),abs(J[n//2-1]))<1e-14,'reflection')
    J[[-1,n//2-1]]=0.
    total=J*(v-np.roll(v,-1))
    def allocation(left):
        return left+np.roll(total-left,1)
    actual=allocation(J*(v-f))
    require(abs(sum(total)-rows[-1]['gas_work'])<1e-14,'first work')
    K=series('entropy')
    qmin=K[0].min()*series('rho')[1]**GAMMA/((GAMMA-1)*n)
    q=series('pressure')[1]/((GAMMA-1)*n)
    # First-step comparison at the same density, momentum and gas fields.
    # The tolerance of 10^-10 is relative to each plane's adiabatic heat.
    minimum=actual+(1-1.e-10)*qmin-q
    equal=allocation(total/2)
    receiver=allocation(np.where(J<0,total,0.))
    donor=allocation(np.where(J>0,total,0.))
    result=dict(a=float(a[1]),min_k=float((K[1]/K[0]).min()),
                planes_below=int(np.count_nonzero(q<qmin*(1-1.e-10))),
                thermal_ratio=float(q.sum()/qmin.sum()),
                equal_to_face=fraction(minimum,equal,actual),
                donor_share=fraction(minimum,receiver,donor),
                independent=intervals(minimum,total,J*(v-f)))
    require(all(abs(math.fsum(z)-math.fsum(total))<1e-15 for z in [actual,equal,donor,receiver]),
            'work not conserved')
    # The donor rule is convex even at a potential extremum.
    if result['donor_share']['feasible']:
        require(result['independent']['feasible'],'constant fraction contradiction')
    if verify:
        verify_lp(minimum,total,J*(v-f),result['independent'])
    return result


def review(verify=False):
    out=dict(archives={},runs={})
    seals=json.loads((ROOT/'local.json').read_bytes())['archives']
    k=np.arange(1,513)
    spline=spline_modes(k)
    for study in (DRIFT,LINEAR,STUDY):
        raw=(BASE/study.source[:10]/(study.name+'.json.gz')).read_bytes()
        require(sha(raw)==seals[study.name],'archive')
        out['archives'][study.name]=sha(raw)
        for key,c in json.loads(gzip.decompress(raw))['cases'].items():
            first,count=key.split('-')
            n=32 if study==STUDY else int(first)
            policy=first if study==STUDY else ('drift' if study==DRIFT else 'linear')
            rows=rows_of(c['csv']['stop'])[:2]
            require([r['step'] for r in rows]==[0,1],'first interval')
            full=check(rows,n,k,spline,verify)
            half=check(rows,n,k[:256],spline[:256])
            for scheme in ('equal_to_face','donor_share','independent'):
                require(full[scheme]['feasible']==half[scheme]['feasible'],'unstable verdict')
            out['runs'][f'{policy}-{n}-{count}']=full
    return out


if __name__=='__main__':
    out=review(sys.argv[1:]==['--verify-lp'])
    dest=ROOT/'shares.json'
    if sys.argv[1:]==['--write']:
        dest.write_text(json.dumps(out,indent=2,sort_keys=True,allow_nan=False)+'\n')
    else:
        def equal(a,b):
            if isinstance(a,dict):
                return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
            if isinstance(a,float):
                return math.isclose(a,b,abs_tol=1.e-9,rel_tol=1.e-9)
            return a==b
        require(sys.argv[1:] in ([],['--verify-lp']) and equal(out,json.loads(dest.read_bytes())),
                'result changed')
    for key,v in out['runs'].items():
        print(key,v['planes_below'],*(v[x]['feasible'] for x in ('equal_to_face','donor_share','independent')))
