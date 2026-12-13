"""Generate accepted plane histories locally, or replay a disjoint chunk on Slurm."""
import csv
import gzip
import hashlib
import json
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


def histories(store):
    rows = {}
    for stem in ('work', 'work-spacing'):
        report = json.loads((store/(stem+'.json')).read_bytes())
        data = json.loads(gzip.decompress((store/(stem+'.csv.json.gz')).read_bytes()))
        for key,text in sorted(data.items()):
            if '-sheet-' not in key or key.endswith('-384'):
                continue
            require(hashlib.sha256(text.encode()).hexdigest() == report['runs'][key]['steps_sha256'],
                    'history changed')
            rows[key] = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(text.splitlines())]
    require(len(rows) == 12, 'history count')
    for key in sorted(rows):
        last = len(rows[key.replace('old-', 'face-')])
        require(61 < last < 193 and len(rows[key]) >= last, 'accepted range')
        _,_,side,label = key.split('-')
        yield key, int(side), 16 if label == '192' else int(label[3:]), rows[key][:last]


def records(store):
    result = []
    for _,n,d,rows in histories(store):
        for row in rows:
            vals = [row[f'{field}_{i}'] for field in ('rho','dm_x') for i in range(n)]
            result.append(' '.join(map(str,[n,1/d,*vals])))
    return result


def execute():
    rank = int(os.environ['SLURM_PROCID'])
    tasks = json.loads(Path('kicks-input.json').read_bytes())
    dest = Path('kicks-'+os.environ['SLURM_JOB_ID'])
    cpus = list(os.sched_getaffinity(0))
    require(len(cpus) == 1 and int(os.environ['SLURM_NTASKS']) == 96, 'task binding')
    path = dest/'sheet-force'
    raw = [subprocess.check_output([str(path)],input=s.encode(),timeout=150).decode()
           for s in tasks[rank::96]]
    result = dict(rank=rank, node=socket.gethostname().split('.')[0], cpu=cpus[0],
                  binary=sha(path), raw=raw)
    (dest/f'{rank}.json').write_text(json.dumps(result,allow_nan=False))


if __name__ == '__main__':
    if len(sys.argv) == 2:
        tasks = records(Path(__file__).resolve().parents[4]/'tests/reference/c2_coupled_box/787eb7e4e3')
        Path(sys.argv[1]).write_text(json.dumps(tasks,allow_nan=False)+'\n')
        print(len(tasks), 'states')
    else:
        execute()
