"""One fixed-smoothing resolution case per isolated Newton team."""
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from infall import checked, join, require, rows_of, sha

N = 32
CASES = [(policy,count,2*count//3) for count in (192,384)
         for policy in ('drift','linear')]


def cold_map(row):
    def x(u):
        return u - row['a']/.4*math.sin(math.tau*(u-.5))/math.tau

    edges = [0.]
    for j in range(1,N):
        lo,hi = 0.,1.
        for _ in range(60):
            mid = (lo+hi)/2
            if x(mid)<j/N:
                lo=mid
            else:
                hi=mid
        edges.append((lo+hi)/2)
    edges.append(1.)
    mean = .16*3/(8*math.pi)
    gas = math.fsum(abs(row[f'rho_{i}']/mean/N-(edges[i+1]-edges[i])) for i in range(N))
    dm = math.sqrt(N*math.fsum((row[f'dm_x_{i}']-x(i/N))**2 for i in range(N)))
    return gas,dm


def measure(text,rank,complete):
    _,count,stop = CASES[rank]
    rows = rows_of(text)
    require(len(rows)==(count if complete else stop)+1,'truncated trajectory')
    first = rows[0]

    def energy(row):
        return row['gas_energy'] + row['dm_kinetic'] + row['a']*row['layer_energy']

    mass = balance = face = kick = work = peak = account = expansion = defect = 0.
    for j,r in enumerate(rows):
        a = .25*2.5**(j/count)
        require(all(map(math.isfinite,r.values())) and r['step']==j and abs(a-r['a'])<1e-14
                and abs(2*(2-1/math.sqrt(a))-r['tau'])<1e-13,'clock or nonfinite row')
        require(min(r['min_p'],r['min_rho'])>0 and (j==0 or 0<r['cfl']<=1)
                and r['tree']==r['groups']==r['covered']==0,'state')
        mean = 3/(8*math.pi)
        mass = max(mass,abs(r['gas_mass']/(.16*mean)-1),abs(r['dm_mass']/(.84*mean)-1),
                   abs(math.fsum(r[f'rho_{i}'] for i in range(N))/(N*.16*mean)-1))
        balance = max(balance,*(abs(r[k]) for k in ('momentum','net_force','pair_identity')))
        if j==0:
            continue
        prev=rows[j-1]
        de = .5*(r['a']-prev['a'])*(r['layer_energy']+prev['layer_energy'])
        expansion += de
        defect += r['energy_defect']
        err = energy(r)-energy(first)-expansion
        account = max(account,abs(err-defect),abs(r['expansion_work']-de))
        peak = max(peak,abs(err)/first['gas_energy'])
        face += abs(r['face_error'])
        kick += abs(r['kick_residual'])
        work += abs(r['gas_work']-r['face_work'])
    gas,dm = cold_map(next(r for r in reversed(rows) if r['a']<=.3125))
    return dict(mass=mass,balance=balance,face=face,kick=kick,work=work,account=account,
                peak=peak,early_gas=gas,early_dm=dm,
                passed=max(mass,balance,face,kick)<1e-10 and max(work,account)<1e-11
                and peak<.001 and max(gas,dm)<.1)


def main():
    phase = sys.argv[1]
    rank = int(os.environ['SLURM_PROCID'])
    require(phase in ('stop','finish') and int(os.environ['SLURM_NTASKS'])==4,'phase')
    policy,count,stop = CASES[rank]
    root = Path('spatial-'+os.environ['SLURM_JOB_ID']).resolve()
    exe = root/'sheet-force'
    identity = sha(exe.read_bytes())
    folder = root/f'{policy}-{count}'
    folder.mkdir(exist_ok=True)
    spec = dict(rank=rank,cpus=sorted(os.sched_getaffinity(0)),node=socket.gethostname().split('.')[0],
                case=CASES[rank],phase=phase,binary=identity)
    require(len(spec['cpus'])==24,'affinity')

    def invoke(label,threads,extra):
        d = folder/label
        d.mkdir()
        options = ['--limited-linear'] if policy=='linear' else []
        cmd = [str(exe),'--infall','--threads',str(threads),*options,str(N),str(count),'0.0625',*extra]
        start=time.monotonic()
        with (d/'steps.csv').open('xb') as data,(d/'stderr').open('xb') as log:
            proc=subprocess.run(cmd,cwd=d,env=dict(os.environ,RAYON_NUM_THREADS=str(threads)),
                                stdout=data,stderr=log,timeout=900)
        spec[label+'_seconds']=time.monotonic()-start
        spec[label+'_exit']=proc.returncode
        raw=(d/'steps.csv').read_bytes()
        spec[label+'_csv']=sha(raw)
        spec[label+'_files'] = {p.name:checked(p,identity) for p in d.glob('*.chk')}
        require(proc.returncode==0,label+' rejected')
        return raw.decode()

    try:
        cadence = ['--checkpoint-steps','24']
        if phase=='finish':
            old=json.loads((folder/'stop.json').read_bytes())
            require(old['checks']['passed'] and old['binary']==identity,'stop preflight')
            original=(folder/'stop/steps.csv').read_text()
            require(sha(original.encode())==old['stop_csv'],'prefix')
            resumed=invoke('finish',24,cadence+['resume',str(folder/'stop/restart.chk')])
            text=join(original,resumed)
            if count==192:
                replay=invoke('midpoint',12,['resume',str(folder/'stop/middle.chk')])
                require(spec['midpoint_files']['end.chk']==spec['finish_files']['end.chk']
                        and replay.splitlines()[2:]==text.splitlines()[count//2+2:],'restart')
        else:
            text=invoke(phase,24,cadence+['--stop-at-step',str(stop)])
            require(set(spec['stop_files'])=={'middle.chk','restart.chk'},'stop inventory')
        spec['checks']=measure(text,rank,phase=='finish')
        require(spec['checks']['passed'],'history failed')
        print(rank,phase,spec['checks'],flush=True)
    finally:
        (folder/(phase+'.json')).write_text(json.dumps(spec,allow_nan=False))


if __name__ == '__main__':
    main()
