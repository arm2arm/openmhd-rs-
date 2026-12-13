"""One case per Slurm allocation, comparing all carriers at common times."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

base = Path.cwd()
binary = str(base / 'c2-mpi')
job = os.environ['SLURM_JOB_ID']
out = base / ('c2-' + job)
out.mkdir()
case, = sys.argv[1:]
if case not in ('offset', 'mode'):
    raise ValueError('unsupported synchronized comparison')
controls = [case, '8', '32', '8', '0']


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(folder, ranks, threads, args, label):
    nodes = min(2, ranks)
    options = ['srun', '--exact', '--mpi=pmix_v4', '--cpu-bind=cores',
               '--kill-on-bad-exit=1', f'--nodes={nodes}', f'--ntasks={ranks}',
               f'--ntasks-per-node={ranks//nodes}', f'--cpus-per-task={threads}',
               f'--error={label}-%t.log', f'--output={label}-%t.txt',
               'python3', '-B', str(base/'affinity.py'), binary]
    start = time.monotonic()
    subprocess.run(options+args, cwd=folder, timeout=160, check=True)
    return time.monotonic()-start


def history(folder):
    with (folder/'run-0.txt').open() as stream:
        return [{k: float(v) for k,v in row.items()} for row in csv.DictReader(stream)]


def compare(folder, name):
    command(folder, 1, 1, ['compare', *controls, str(out/'serial'/name), name], name)
    label, step, g, d = (folder/(name+'-0.txt')).read_text().split()
    require(label == 'COMPARE' and int(step) == (4 if name == 'middle.chk' else 8)
            and max(float(g), float(d)) < 1e-10, 'state difference')
    return [float(g),float(d)]


def run(label, ranks, threads, restart=None):
    dst = out/label
    dst.mkdir()
    start = 4 if restart else 0
    args = ['serial' if label == 'serial' else str(threads), *controls]
    if restart:
        args += ['resume', str(out/restart/'middle.chk')]
    wall = command(dst, ranks, threads, args, 'run')
    rows = history(dst)
    ref = history(out/'serial')[start:]
    require(len(rows) == len(ref) == 9-start, 'incomplete trajectory')
    for j,(r,q) in enumerate(zip(rows,ref), start):
        require(all(math.isfinite(x) for x in r.values()) and r['step'] == j, 'nonfinite or missing row')
        require(all(r[k] == q[k] for k in ('a','tau','covered','groups')), 'clock or tree inventory')
        require(r['min_p'] > 0 and r['min_rho'] > 0 and 0 <= r['cfl'] <= 1, 'state')
        require(max(abs(r[k]) for k in ('momentum','net_force','face_error','kick_residual','pair_identity')) < 1e-10, 'balance')
        require(max(abs(r[k]/q[k]-1) for k in ('gas_mass','dm_mass')) < 1e-10, 'mass')
    records = []
    differences = {}
    if label != 'serial':
        cpus = {}
        for rank in range(ranks):
            lines = (dst/f'run-{rank}.log').read_text().splitlines()
            mask, = [json.loads(v[8:]) for v in lines if v.startswith('binding ')]
            cpu = set(mask['cpus'])
            used = cpus.setdefault(mask['node'],set())
            require(len(cpu)==threads and used.isdisjoint(cpu), 'affinity')
            used.update(cpu)
            info, = [v.split() for v in lines if v.startswith('COUPLED ')]
            ri, size, team, work, pairs, calls, rx = map(int, info[1:8])
            require((ri,size,team,calls)==(rank,ranks,threads,len(rows)) and work>0 and rx>0, 'work or rank')
            records.append(dict(rank=rank,work=work,pairs=pairs,received=rx,wall=float(info[8])))
        require(len(cpus)==2 and all(len(v)==threads*(ranks//2) for v in cpus.values()),'two nodes')
        require(sum(r['work'] for r in records)==6*512*(8-start), 'two sweeps per interval')
        require(sum(r['pairs'] for r in records)==sum(r['covered'] for r in rows), 'short pair coverage')
        for name in (['end.chk'] if restart else ['middle.chk','end.chk']):
            differences[name] = compare(dst,name)
    print(label, 'elapsed',wall,'errors',differences,flush=True)
    return dict(name=label,ranks=ranks,threads=threads,start=start,wall=wall,records=records,
                differences=differences,end=digest(dst/'end.chk'),rows=rows)


result = dict(job=job,source=(base/'c2-revision').read_text().strip(),binary=digest(Path(binary)),
              driver=digest(Path(__file__)),launcher=digest(base/'affinity.py'),case=controls,runs=[])
for spec in [('serial',1,1), ('two',2,1), ('four',4,1), ('resume-four',4,1,'two'),
             ('full',96,1), ('hybrid',8,12), ('resume-hybrid',8,12,'full')]:
    result['runs'].append(run(*spec))
    (out/'measurements.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
print('COMPLETE',job,flush=True)
