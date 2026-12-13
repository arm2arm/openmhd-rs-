"""Static work comparison on sealed histories. No alternative trajectory is integrated."""
import gzip
import json
import math
from pathlib import Path
import sys
import tarfile

from kicks import histories, records, require, sha
from review_kicks import GAMMA, field, interval, unpack
from review_layers import STORE, HERE, sha_from

SOURCE = '7a33fecf5e184cf1775f7f8a6ca4707ff5a3d042'
FILES = ('volumes.py','volumes.sh','VOLUMES.md')
PACK = STORE/'volumes.json.gz'
REPORT = STORE/'volumes-summary.json'


def freeze(path, job):
    folder = 'volumes-'+job
    with tarfile.open(path) as a:
        def get(name):
            return a.extractfile(name).read()
        log = get(folder+'.log').decode().splitlines()
        source = get(folder+'/revision').decode().strip()
        require(source in log and log[-1]=='COMPLETE '+job, 'completion')
        counts = [int(s.split()[3]) for s in log if s.startswith('test result: ok.') and '0 failed' in s]
        require(sorted(counts)==[5,11,16,16], 'release tests')
        binary, = [s.split()[0] for s in log if s.endswith('  '+folder+'/sheet-force')]
        sums = {v:k for k,v in (s.split() for s in get('volumes.sha256').decode().splitlines())}
        require(all(f+': OK' in log for f in sums)
                and sha_from(get('volumes-input.json')) == sums['volumes-input.json'], 'inputs')
        workers = [json.loads(get(folder+'/'+str(i)+'.json')) for i in range(96)]
        return dict(job=job,source=source,binary=binary,files=sums,workers=workers,
                    tests=counts,log_sha256=sha_from(get(folder+'.log')))


def decode(record, prev):
    tasks = records(STORE)
    sums = record['files']
    require(record['source']==SOURCE and sorted(record['tests'])==[5,11,16,16]
            and sums['volumes-revision']==sha_from((SOURCE+'\n').encode())
            and all(sums[name] == sha(HERE/name) for name in FILES)
            and sums['volumes-input.json']==sha_from((json.dumps(tasks)+'\n').encode())
                ==prev['files']['kicks-input.json'],'revision or sample mismatch')
    raw = [None]*len(tasks)
    affinity = {}
    require(len(record['workers'])==96,'worker count')
    for rank,w in enumerate(record['workers']):
        require(w['rank']==rank and w['binary']==record['binary']
                and len(w['raw'])==len(tasks[rank::96]),'worker')
        raw[rank::96] = w['raw']
        affinity.setdefault(w['node'],set()).add(w['cpu'])
    require(len(affinity)==2 and all(len(c)==48 for c in affinity.values()),'bindings')
    return iter(raw)


def measure(n, previous, raw, check):
    vals = list(map(float,raw.split()))
    require(len(vals)==5*n and all(map(math.isfinite,vals)),'potential inventory')
    g = vals[:3*n:3]+vals[3*n::2]
    v = vals[1:3*n:3]+vals[3*n+1::2]
    f = vals[2:3*n:3]
    rows = [list(map(float,s.split())) for s in previous.splitlines()[1:]]
    check('gas_and_dm',max(abs(q[4]-a) for q,a in zip(rows,g)))
    check('net_force',abs(math.fsum(q[0]*a for q,a in zip(rows,g))))
    check('face_force',max(abs(g[i]-n*(f[i-1]-f[i])) for i in range(n)))
    return dict(g=g[:n],v=v[:n],f=f)


def alternatives(n, x, y, check):
    mid = math.sqrt(x['a']*y['a'])
    d,e = 2*(math.sqrt(mid)-math.sqrt(x['a'])),2*(math.sqrt(y['a'])-math.sqrt(mid))
    def mean(k):
        return [.5*(x['a']*u+y['a']*v) for u,v in zip(x[k],y[k])]
    v, f = mean('v'), mean('f')
    delta = [m-b for m,b in zip(x['m'],y['m'])]
    flux = [math.fsum(delta[:i+1]) for i in range(n)]
    jump = [j*(v[i]-v[(i+1)%n]) for i,j in enumerate(flux)]
    equal = [.5*(jump[i-1]+jump[i]) for i in range(n)]
    work = [flux[i-1]*(f[i-1]-v[i])+flux[i]*(v[i]-f[i]) for i in range(n)]
    expected = math.fsum(u*m for u,m in zip(v,delta))
    for k,w in (('equal',equal),('face',work)):
        check(k+'_balance',abs(math.fsum(w)-expected))
    for i in range(n):
        first,last = d*x['g'][i],e*y['g'][i]
        kinetic = (x['m'][i]*first*(x['q'][i]+.5*first)
                   +y['m'][i]*last*(y['q'][i]-.5*last))
        factor = n*(GAMMA-1)/(n*y['m'][i])**GAMMA
        yield dict(equal=(equal[i]-kinetic)*factor,face=(work[i]-kinetic)*factor)


def profile(name,n,rows,baseline,raw,check):
    active = name.startswith('face-')
    early = max(j for j,r in enumerate(rows) if r['a']<=.3125)
    keys = ('actual','equal','face')
    acc = [{k:0. for k in keys} for _ in range(n)]
    hydro = [0.]*n
    result = {k:dict(minimum=1.,step=0,plane=0,nonpositive=0) for k in keys}
    for j in range(len(rows)):
        old = next(baseline)
        y,_ = field(name,n,rows,j,old)
        vol = measure(n,old,next(raw),check)
        if j==0:
            initial = y['k']
        else:
            orig,_,_ = interval(n,x,y,rows[j],active)
            other = alternatives(n,{**x,**last},{**y,**vol},check)
            for i,(base,trial) in enumerate(zip(orig,other)):
                hydro[i] += base['hydro']/initial[i]
                for k,change in dict(actual=base['source'],**trial).items():
                    acc[i][k] += change/initial[i]
                    val = 1.+hydro[i]+acc[i][k]
                    if k=='actual':
                        check('history',abs(val-y['k'][i]/initial[i]))
                    if val < result[k]['minimum']:
                        result[k].update(minimum=val,step=j,plane=i)
                    result[k]['nonpositive'] += int(val<=0)
            if j in (early,len(rows)-1):
                for k in keys:
                    result[k]['early' if j==early else 'last'] = max(abs(a[k]) for a in acc)
        x,last = y,vol
    return result


def audit(record):
    def load(stem):
        return json.loads(gzip.decompress((STORE/(stem+'.json.gz')).read_bytes()))
    prev = load('kicks')
    baseline = unpack(prev,load('layers'))
    raw = decode(record,prev)
    maxima = {}
    def check(key,value):
        require(math.isfinite(value) and value<1e-10,(key,value))
        maxima[key] = max(maxima.get(key,0.),value)
    runs = {name:profile(name,n,rows,baseline,raw,check) for name,n,_,rows in histories(STORE)}
    require(next(raw,None) is None and next(baseline,None) is None, 'leftover records')
    decision = {}
    for trial in ('equal','face'):
        early = all(r[trial]['early']<r['actual']['early'] for k,r in runs.items()
                    if k.startswith('face-') and k.endswith('-192'))
        positive = all(r[trial]['minimum']>0 for k,r in runs.items() if k.startswith('face-'))
        decision[trial] = dict(early=early,positive=positive,eligible=early and positive)
    return dict(job=record['job'],binary=record['binary'],source=record['source'],states=prev_count(prev),
                maxima=maxima,tests=record['tests'],decision=decision,runs=runs)


def prev_count(record):
    return sum(len(w['raw']) for w in record['workers'])


if __name__ == '__main__':
    creating = len(sys.argv)>1
    record = (freeze(Path(sys.argv[1]),sys.argv[2]) if creating else
              json.loads(gzip.decompress(PACK.read_bytes())))
    summary = audit(record)
    if creating:
        PACK.write_bytes(gzip.compress(json.dumps(record,sort_keys=True,allow_nan=False).encode(),mtime=0))
        REPORT.write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    else:
        require(json.loads(REPORT.read_bytes())==summary,'volume summary changed')
    print(summary['states'],summary['maxima'],summary['decision'])
    for k,r in summary['runs'].items():
        if k.startswith('face-'):
            print(k,*[[round(r[s][v],5) for v in ('early','minimum')] for s in ('actual','equal','face')])
