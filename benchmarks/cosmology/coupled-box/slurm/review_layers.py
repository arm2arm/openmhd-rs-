"""Reconcile the 96 independent Newton force samples using archived histories."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tarfile

from layers import prepare, require, sha

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
STORE = ROOT/'tests/reference/c2_coupled_box/787eb7e4e3'
FILES = ('layers.py', 'layers.sh', 'LAYERS.md')


def rms(m, v):
    return math.sqrt(math.fsum(w*x*x for w,x in zip(m,v))/math.fsum(m))


def compare(task, data):
    n = task['n']
    header, *lines = data.splitlines()
    pairs, mesh, tree = header.split()
    require(len(lines) == 2*n and all(math.isfinite(float(x)) for x in (mesh,tree)),
            'layer inventory')
    cols = [list(map(float,row.split())) for row in lines]
    require(all(len(row) == 6 and all(map(math.isfinite,row)) for row in cols), 'fields')
    m, g, phi, planes, slabs, transverse = zip(*cols)
    require(min(m) > 0 and min(transverse) >= 0
            and abs(math.fsum(m)-3/(8*math.pi)) < 1e-12, 'mass or transverse force')
    balance = max(abs(math.fsum(w*x for w,x in zip(m,field))) for field in (g,planes,slabs))
    particle = max(abs(u-v) for u,v in zip(g[n:],task['inferred']))
    energy = max(abs(float(mesh)-task['mesh']),abs(float(tree)-task['tree']),
                 abs(.5*math.fsum(w*p for w,p in zip(m,phi))-float(mesh)-float(tree)))
    checks = dict(coverage=int(pairs)==task['pairs'], energy=energy<1e-10,
                  reciprocal=balance<1e-10, transverse=max(transverse)<1e-10,
                  particle=particle<1e-7)
    def relative(source,target):
        return rms(m[:n],[b-a for a,b in zip(source,target)])/rms(m[:n],source)
    centered = [n*.5*(phi[(i-1)%n]-phi[(i+1)%n]) for i in range(n)]
    return dict(name=task['name'],step=task['step'],a=task['a'],early=task['early'],
                last=task['last'],checks=checks,particle=particle,energy=energy,balance=balance,
                transverse=max(transverse),pairs=int(pairs),projection=relative(g,planes),
                averaging=relative(planes,slabs),centered=relative(g,centered),
                combined=relative(g,slabs))


def read_job(path, job):
    folder = 'layers-'+job
    with tarfile.open(path) as archive:
        def get(name):
            return archive.extractfile(name).read()
        log = get(folder+'.log').decode().splitlines()
        source = get(folder+'/revision').decode().strip()
        require(source in log and log[-1]=='COMPLETE '+job
                and any('3 passed; 0 failed' in s for s in log)
                and any('9 passed; 0 failed' in s for s in log), 'preflight or job')
        binary, = [s.split()[0] for s in log if s.endswith('  '+folder+'/sheet-force')]
        sums = {v:k for k,v in (s.split() for s in get('layers.sha256').decode().splitlines())}
        require(all(f+': OK' in log for f in sums)
                and sha_from(get('layers-input.json')) == sums['layers-input.json']
                and json.loads(get('layers-input.json')) == prepare(STORE)
                and sha_from(get(folder+'/revision')) == sums['layers-revision'], 'staged inputs')
        raw = [json.loads(get(folder+'/'+str(i)+'.json')) for i in range(96)]
    return dict(job=job,source=source,binary=binary,files=sums,raw=raw)


def sha_from(data):
    return hashlib.sha256(data).hexdigest()


def review(record):
    tasks = prepare(STORE)
    require(record['source'] == '27988fff9231a9519d2c9819aa61d3ca9146e87d'
            and sha_from((record['source']+'\n').encode()) == record['files']['layers-revision'],
            'revision changed')
    require(all(sha(HERE/f)==record['files'][f] for f in FILES)
            and sha_from((json.dumps(tasks,allow_nan=False)+'\n').encode())
                == record['files']['layers-input.json'], 'replay inputs changed')
    require(len(record['raw']) == len(tasks) == 96,'task count')
    affinity = {}
    rows = []
    for i,(task,obs) in enumerate(zip(tasks,record['raw'])):
        require(obs['binary']==record['binary'] and obs['rank']==i, 'driver')
        affinity.setdefault(obs['node'],set()).add(obs['cpu'])
        rows.append(compare(task, obs['raw']))
    require(len(affinity)==2 and all(len(c)==48 for c in affinity.values()), 'bindings')
    return rows


if __name__ == '__main__':
    dest = STORE/'layers.json.gz'
    if len(sys.argv)>1:
        record = read_job(Path(sys.argv[1]),sys.argv[2])
    else:
        record = json.loads(gzip.decompress(dest.read_bytes()))
    rows = review(record)
    checks = {k:sum(r['checks'][k] for r in rows) for k in rows[0]['checks']}
    print('Checks',checks)
    print('Maxima',{k:max(r[k] for r in rows) for k in ('particle','balance','energy','transverse')})
    for r in rows:
        if r['early'] or not all(r['checks'].values()):
            print(r['name'],r['step'],*[round(100*r[k],5) for k in
                ('projection','averaging','centered','combined')],[k for k,v in r['checks'].items() if not v])
    if len(sys.argv)>1:
        dest.write_bytes(gzip.compress(json.dumps(record,sort_keys=True,allow_nan=False).encode(),mtime=0))
    require(min(checks.values())==96, 'reconstructed force or catalogue mismatch')
