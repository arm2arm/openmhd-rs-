"""One physical case per isolated Newton team. Preserve failed attempts in place."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

CASES = [(8,192,97),(16,192,124),(8,384,193),(16,384,247)]
OLD = [3.509605942616305,1.1327646342021458,3.509857816218264,1.1329326767877772]
RESET = {'energy_defect','expansion_work','face_work','gas_work','mass_transport',
         'face_error','kick_residual','cfl'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def checked(path, exe):
    b = path.read_bytes()
    require(b[:16]==b'OPENMHD-RESTART\0' and b[104:136].hex()==exe
            and sha(b[:-32])==b[-32:].hex(),'restart digest')
    return sha(b)


def rows_of(text):
    return [{k:float(v) for k,v in row.items()} for row in csv.DictReader(text.splitlines())]


def join(first,second):
    a,b = rows_of(first)[-1], rows_of(second)[0]
    require(set(a)==set(b) and all(b[k]==(0 if k in RESET else a[k]) for k in a),'resume')
    require(first.splitlines()[0]==second.splitlines()[0] and first.endswith('\n'),'CSV')
    return first+''.join(second.splitlines(keepends=True)[2:])


def validate(text,rank,complete):
    n,count,stop = CASES[rank]
    rows = rows_of(text)
    require(len(rows)==(count if complete else stop)+1,'truncated')
    first = rows[0]
    mean = .16*3/(8*math.pi)
    max_mass = max_balance = peak = account = 0.
    kmin = 1.
    expansion = defect = residual = face = kick = 0.
    def energy(r):
        return r['gas_energy']+r['dm_kinetic']+r['a']*r['layer_energy']
    def kratio(r):
        return min(r[f'entropy_{i}']/first[f'entropy_{i}'] for i in range(n))
    for j,r in enumerate(rows):
        a = .25*2.5**(j/count)
        require(all(map(math.isfinite,r.values())) and r['step']==j and abs(a-r['a'])<1e-14
                and abs(2*(2-1/math.sqrt(a))-r['tau'])<1e-13,'clock')
        require(min(r['min_p'],r['min_rho'])>0 and (j==0 or 0<r['cfl']<=1)
                and r['tree']==r['groups']==r['covered']==0,'state')
        max_mass = max(max_mass,abs(r['gas_mass']/mean-1),abs(r['dm_mass']/(.84*3/(8*math.pi))-1),
                       abs(math.fsum(r[f'rho_{i}'] for i in range(n))/(n*mean)-1))
        max_balance = max(max_balance,*(abs(r[k]) for k in ('net_force','momentum','pair_identity')))
        kmin = min(kmin,kratio(r))
        if j==0:
            continue
        prev = rows[j-1]
        de = .5*(r['a']-prev['a'])*(r['layer_energy']+prev['layer_energy'])
        expansion += de
        defect += r['energy_defect']
        residual += abs(r['gas_work']-r['face_work'])
        face += abs(r['face_error'])
        kick += abs(r['kick_residual'])
        error = energy(r)-energy(first)-expansion
        account = max(account,abs(error-defect),abs(r['expansion_work']-de))
        peak = max(peak,abs(error)/first['gas_energy'])
    cold = next(r for r in reversed(rows) if r['a']<=.3125)
    def x(u):
        return u-(cold['a']/.4)*math.sin(math.tau*(u-.5))/math.tau
    edges = [0.]
    for i in range(1,n):
        lo,hi = 0.,1.
        for _ in range(60):
            mid = .5*(lo+hi)
            if x(mid)<i/n:
                lo=mid
            else:
                hi=mid
        edges.append(.5*(lo+hi))
    edges.append(1.)
    dm = n*math.sqrt(math.fsum((cold[f'dm_x_{i}']-x(i/n))**2 for i in range(n))/n)
    gas = math.fsum(abs(cold[f'rho_{i}']/mean-n*(edges[i+1]-edges[i])) for i in range(n))/n
    result = dict(mass=max_mass,balance=max_balance,face=face,kick=kick,account=account,
                  peak=peak,residual=residual,early_dm=dm,early_gas=gas,
                  minimum_k=kmin,early_k=kratio(cold),last_k=kratio(rows[-1]),
                  min_pressure=min(r['min_p'] for r in rows),last_a=rows[-1]['a'])
    result['passed'] = (max(max_mass,max_balance,face,kick)<1e-10 and max(account,residual)<1e-11
                        and gas<.1 and dm<.1 and kmin>0 and peak<.1*OLD[rank])
    return result


def launch():
    rank = int(os.environ['SLURM_PROCID'])
    phase = sys.argv[1]
    require(phase in ('stop','finish') and int(os.environ['SLURM_NTASKS'])==4,'phase')
    cpus = sorted(os.sched_getaffinity(0))
    require(len(cpus)==24,'CPU affinity')
    n,count,stop = CASES[rank]
    root = Path('infall-'+os.environ['SLURM_JOB_ID']).resolve()
    exe = root/'sheet-force'
    identity = sha(exe.read_bytes())
    folder = root/f'{n}-{count}'
    folder.mkdir(exist_ok=True)
    spec = dict(rank=rank,cpus=cpus,node=socket.gethostname().split('.')[0],case=CASES[rank],
                phase=phase,binary=identity)
    def invoke(label,threads,extra):
        directory = folder/label
        directory.mkdir()
        cmd = [str(exe),'--infall','--threads',str(threads),str(n),str(count),'0.0625',*extra]
        start=time.monotonic()
        with (directory/'steps.csv').open('xb') as stream, (directory/'stderr').open('xb') as err:
            p = subprocess.run(cmd,cwd=directory,env=dict(os.environ,RAYON_NUM_THREADS=str(threads)),
                               stdout=stream,stderr=err,timeout=500)
        spec[label+'_seconds']=time.monotonic()-start
        spec[label+'_exit']=p.returncode
        data = (directory/'steps.csv').read_bytes()
        spec[label+'_csv']=sha(data)
        spec[label+'_files'] = {f.name:checked(f,identity) for f in directory.glob('*.chk')}
        require(p.returncode==0,label+' rejected')
        return data.decode()
    try:
        cadence = ['--checkpoint-steps','24']
        if phase=='stop':
            text = invoke('stop',24,cadence+['--stop-at-step',str(stop)])
            require(set(spec['stop_files'])=={'middle.chk','restart.chk'},'early checkpoint')
        else:
            old = json.loads((folder/'stop.json').read_bytes())
            require(old['checks']['passed'] and old['binary']==identity,'stop preflight')
            original = (folder/'stop/steps.csv').read_text()
            require(sha(original.encode())==old['stop_csv'],'prefix')
            resumed = invoke('finish',24,cadence+['resume',str(folder/'stop/restart.chk')])
            text = join(original,resumed)
            if count==192:
                replay = invoke('midpoint',1,['resume',str(folder/'stop/middle.chk')])
                require(spec['midpoint_files']['end.chk']==spec['finish_files']['end.chk']
                        and replay.splitlines()[2:]==text.splitlines()[count//2+2:],'restart')
        spec['checks'] = validate(text,rank,phase=='finish')
        require(spec['checks']['passed'],'history failed')
        print(rank,phase,spec['checks'],flush=True)
    finally:
        (folder/(phase+'.json')).write_text(json.dumps(spec,allow_nan=False))


if __name__ == '__main__':
    launch()
