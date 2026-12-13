"""Construct the 96 static inputs and run one independent replay on each CPU."""
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(store):
    rows = {}
    for stem in ('work', 'work-spacing'):
        report = json.loads((store/(stem+'.json')).read_bytes())
        histories = json.loads(gzip.decompress((store/(stem+'.csv.json.gz')).read_bytes()))
        for key,text in histories.items():
            if '-sheet-' not in key or key.endswith('-384'):
                continue
            require(hashlib.sha256(text.encode()).hexdigest() == report['runs'][key]['steps_sha256'],
                    'history changed')
            rows[key] = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(text.splitlines())]
    tasks = []
    for n in (8,16):
        for d in (8,16,32):
            suffix = '192' if d == 16 else f'eps{d}'
            names = [f'{method}-sheet-{n}-{suffix}' for method in ('old','face')]
            last = min(len(rows[k]) for k in names)-1
            require(60 < last < 192, 'missing failure')
            for name in names:
                data = rows[name]
                early = max(j for j,r in enumerate(data) if r['a'] <= .3125)
                for j in (0,12,24,36,early,60,(60+last)//2,last):
                    r = data[j]
                    # Infer the first kick at j, or the final kick into j when
                    # j is the last sample shared by both sources.
                    a,b = (data[j],data[j+1]) if j < last else (data[j-1],data[j])
                    midpoint = math.sqrt(a['a']*b['a'])
                    drift = 2*(1/math.sqrt(a['a'])-1/math.sqrt(b['a']))
                    inferred = []
                    for i in range(n):
                        p = (b[f'dm_x_{i}']-a[f'dm_x_{i}'])/drift
                        if j < last:
                            g = (p-a[f'dm_q_{i}'])/(2*(math.sqrt(midpoint)-math.sqrt(a['a'])))
                        else:
                            g = (b[f'dm_q_{i}']-p)/(2*(math.sqrt(b['a'])-math.sqrt(midpoint)))
                        inferred.append(g)
                    values = [r[f'{field}_{i}'] for field in ('rho','dm_x') for i in range(n)]
                    tasks.append(dict(name=name,step=j,n=n,d=d,a=r['a'],early=j==early,last=j==last,
                        record=' '.join(map(str,[n,1/d,*values])), inferred=inferred,
                        mesh=r['mesh_pair'],tree=r['tree'],pairs=int(r['covered'])))
    require(len({(v['name'],v['step']) for v in tasks}) == len(tasks) == 96,'input inventory')
    return tasks


def execute():
    rank = int(os.environ['SLURM_PROCID'])
    task = json.loads(Path('layers-input.json').read_bytes())[rank]
    dest = Path('layers-'+os.environ['SLURM_JOB_ID'])
    cpus = list(os.sched_getaffinity(0))
    require(len(cpus) == 1, 'overlapping task')
    path = dest/'sheet-force'
    raw = subprocess.check_output([str(path)],input=task['record'].encode(),timeout=150)
    result = dict(rank=rank, node=socket.gethostname().split('.')[0], cpu=cpus[0],
                  binary=sha(path), raw=raw.decode())
    (dest/f'{rank}.json').write_text(json.dumps(result,allow_nan=False))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(json.dumps(prepare(Path(__file__).resolve().parents[4]/
            'tests/reference/c2_coupled_box/787eb7e4e3'),allow_nan=False)+'\n')
    else:
        execute()
