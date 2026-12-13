"""Reconcile stored energy and estimate the effect of spatial averaging.

No states are evolved or repaired. This audit leaves all physical verdicts
to review_infall.py and review_spatial.py.
"""
import gzip
import json
import math
import sys

from review_infall import (BASE, DRIFT, LINEAR, audit, join, require, rows_of, sha)
from review_spatial import ROOT, STUDY, audit as spatial_audit

GAMMA = 5/3


def planes(row,n):
    # Unit transverse area. The last three columns are extensive.
    for i in range(n):
        mass = row[f'rho_{i}']/n
        q = row[f'q_{i}']
        thermal = row[f'pressure_{i}']/(n*(GAMMA-1))
        yield mass,mass*q,thermal+.5*mass*q*q


def totals(cells):
    mass,momentum,energy=map(math.fsum,zip(*cells))
    kinetic=math.fsum(.5*p*p/m for m,p,_ in cells)
    return mass,momentum,energy,kinetic


def budget(rows,n):
    k0=min(rows[0][f'entropy_{i}'] for i in range(n))
    initial=rows[0]['gas_energy']
    defect=peak=closure=0.
    for r in rows:
        gas=list(planes(r,n))
        mass,p,total,kinetic=totals(gas)
        closure=max(closure,abs(total-r['gas_energy'])/initial)
        require(abs(mass-r['gas_mass'])<1e-10 and closure<1e-10,'plane budget')
        bound=k0*math.fsum((m*n)**GAMMA for m,_,_ in gas)/(n*(GAMMA-1))
        defect+=r['energy_defect']
        peak=max(peak,abs(defect))
    thermal=total-kinetic
    # Hold masses, DM and the potential fixed. Charge the integrated
    # defect entirely to gas heat, as a diagnostic only.
    gap=bound-thermal
    available=kinetic-.5*p*p/mass
    require(available>0 and peak>0,'vanishing kinetic energy or residual')
    return dict(last_step=int(r['step']),last_a=r['a'],closure=closure,
                thermal_ratio=thermal/bound,corrected_ratio=(thermal-defect)/bound,
                peak_error_over_initial=peak/initial,
                deficit_over_initial=max(0.,gap)/initial,
                deficit_over_peak_error=max(0.,gap)/peak,
                required_kinetic_fraction=max(0.,gap+defect)/available)


def restrict(coarse,fine,n):
    # Equal volumes and aligned x boundaries. Add mass, momentum and
    # total energy first. Velocity variance becomes unresolved heat.
    left=list(planes(coarse,n))
    right=list(planes(fine,2*n))
    merged=[tuple(a+b for a,b in zip(u,v)) for u,v in zip(right[::2],right[1::2])]
    m0,p0,e0,t0=totals(left)
    mf,pf,ef,tf=totals(right)
    mm,pm,em,tm=totals(merged)
    variance=math.fsum(.5*l*r/(l+r)*(u/l-v/r)**2
                        for (l,u,_),(r,v,_) in zip(right[::2],right[1::2]))
    residual=max(abs(mm-mf)/mf,abs(pm-pf)/mf,abs(em-ef)/ef,abs(tm+variance-tf)/ef)
    require(residual<1e-11 and abs(mf-m0)<1e-10 and abs(pf-p0)<1e-10,'restriction')
    tmean=.5*(tf+t0)
    require(tmean>0 and em>tm and e0>t0 and ef>tf,'invalid energy')
    return dict(step=int(coarse['step']),a=coarse['a'],closure=residual,
                density_l1=math.fsum(abs(m-r) for (m,_,_),(r,_,_) in zip(left,merged))/m0,
                velocity_rms=math.sqrt(math.fsum(.5*(m+r)*(p/m-q/r)**2
                    for (m,p,_),(r,q,_) in zip(left,merged))/m0),
                native_heat_ratio=(ef-tf)/(e0-t0),restricted_heat_ratio=(em-tm)/(e0-t0),
                unresolved_fraction=variance/(em-tm),kinetic_change=(tm-t0)/tmean)


def build(studies):
    output=dict(archives={},runs={},matched={})
    saved={}
    for study in studies:
        root=BASE/study.source[:10]
        raw=(root/(study.name+'.json.gz')).read_bytes()
        packet=json.loads(gzip.decompress(raw))
        verified=spatial_audit(packet) if study==STUDY else audit(packet,study)
        require(verified==json.loads((root/(study.name+'-summary.json')).read_bytes()),'source')
        output['archives'][study.name]=dict(source=study.source,sha256=sha(raw),job=packet['job'])
        for key,case in packet['cases'].items():
            first,count=key.split('-')
            n=32 if study==STUDY else int(first)
            policy=first if study==STUDY else ('drift' if study==DRIFT else 'linear')
            parts=case['csv']
            text=parts['stop']
            if 'finish' in parts and rows_of(parts['finish']):
                text=join(text,parts['finish'])
            rows=rows_of(text)
            require(all(r['step']==j for j,r in enumerate(rows)),'step sequence')
            result=budget(rows,n)
            bound=verified['runs'][key]['thermal_bound']
            require(abs(result['thermal_ratio']-bound['last_ratio'])<1e-10
                    and result['last_step']==bound['last_step'],'adiabatic bound')
            output['runs'][f'{policy}-{n}-{count}']=result
            saved[policy,count,n]=rows
    for (policy,count,n),rows in sorted(saved.items()):
        if (policy,count,2*n) not in saved:
            continue
        fine=saved[policy,count,2*n]
        size=min(len(rows),len(fine))
        require(all(a['a']==b['a'] for a,b in zip(rows,fine)),'clock mismatch')
        early=max(i for i,r in enumerate(rows[:size]) if r['a']<=.3125)
        output['matched'][f'{policy}-{n}-{2*n}-{count}']={
            label:restrict(rows[i],fine[i],n) for label,i in
            [('initial',0),('early',early),('last_common',size-1)]}
    return output


if __name__=='__main__':
    dest=ROOT/'heat.json'
    result=build((DRIFT,LINEAR,STUDY))
    if sys.argv[1:]==['--write']:
        dest.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
    else:
        require(not sys.argv[1:] and result==json.loads(dest.read_bytes()),'changed heat audit')
    print('Verified budgets for',len(result['runs']),'trajectories and',
          len(result['matched']),'resolution pairs. Physical verdicts unchanged.')
