"""Reconcile the raw segmented MPI reports and all force-call counts."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys

from archive import HERE, ROOT, INTERVAL, pack, read, require, sha
from check_segments import ARGS

STORE = ROOT/'1a34017243'
DEST = STORE/'segments.json.gz'


def collect(folder):
    sys.path.insert(0,str(HERE.parents[1]/'m2/c03/recovery'))
    from reduce import outputs, digest
    out,uid = outputs(folder)
    out = out/'outputs'
    build = read(out/'build.json')
    report = read(out/'segments.json')
    require(build['passed'] and build['source'].startswith(STORE.name)
            and build['snapshot']==digest(folder/'stage/snapshot.json')
            and build['runtime']==digest(out/'runtime.json')
            and build['binary_sha256']==report['binary']
            and build['script']==digest(folder/'stage/check_segments.py')==report['script']
            and len(build['commands'])==3 and all(c['status']==0 and c['sha']==digest(out/f'log{i}.txt')
                for i,c in enumerate(build['commands'])), 'release')
    require('11 passed; 0 failed' in (out/'log0.txt').read_text(), 'preflight')
    return dict(workflow=uid,build=digest(out/'build.json'),source=build['source'],
                protocol=digest(HERE/'SEGMENTS.md'),data=report)


def audit(record):
    r = record['data']
    require(record['source'].startswith(STORE.name) and record['protocol']==sha((HERE/'SEGMENTS.md').read_bytes())
            and r['config']==ARGS and r['script']==sha((HERE/'check_segments.py').read_bytes()),
            'method')
    traces = {}
    for key,ranks,start,stop in [('reference',0,0,8),('first',2,0,3),('last',4,3,8)]:
        run = r[key]
        rows = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(run['trace'].splitlines())]
        traces[key] = rows
        require([v['step'] for v in rows]==list(range(start,stop+1)), 'step inventory')
        require(run['ranks']==len(run['calls'])==ranks and set(run['files'])==
                ({'restart.chk'} if stop==3 else {'middle.chk','end.chk','restart.chk'}),'layout')
        for rank,c in enumerate(run['calls']):
            require(c[0]=='COUPLED' and list(map(int,c[1:4]))==[rank,ranks,1]
                    and int(c[6])==len(rows) and int(c[4])>0 and int(c[7])>0,'per-rank totals')
        if ranks:
            require(sum(int(c[4]) for c in run['calls'])==6*8**3*(stop-start) and
                    sum(int(c[5]) for c in run['calls'])==sum(v['covered'] for v in rows),
                    'pair or face coverage')
        for j,row in enumerate(rows,start):
            ref = traces['reference'][j]
            require(all(map(math.isfinite,row.values())) and min(row['min_rho'],row['min_p'])>0
                    and 0<=row['cfl']<=1 and all(row[k]==ref[k] for k in ('a','tau','groups','covered'))
                    and max(abs(row[k]) for k in ('net_force','momentum','kick_residual','face_error','pair_identity'))<1e-10
                    and all(abs(row[k]/ref[k]-1)<1e-10 for k in ('gas_mass','dm_mass')), 'trajectory')
    require(all(v==0 for k,v in traces['last'][0].items() if k in INTERVAL),'reset diagnostics')
    for part,step in [('middle.chk',4),('restart.chk',6),('end.chk',8)]:
        d = r['differences'][part]
        require(d['step']==step and 0<=d['gas']<=1e-10 and 0<=d['dm']<=1e-10,'state')
        print(step,'gas',d['gas'],'particles',d['dm'])


if __name__ == '__main__':
    if len(sys.argv)==2:
        result = collect(Path(sys.argv[1]))
        audit(result)
        STORE.mkdir(parents=True,exist_ok=True)
        pack(DEST,result)
    else:
        audit(json.loads(gzip.decompress(DEST.read_bytes())))
