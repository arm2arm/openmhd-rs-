"""Reconcile each accepted step of the 12 coupled histories up to the shared stops."""
import gzip
import json
import math
from pathlib import Path
import sys
import tarfile

from kicks import histories, records, require, sha
from review_layers import HERE, STORE, compare, prepare, review, sha_from

GAMMA = 5/3
FILES = ('kicks.sh','kicks.py','KICKS.md')


def freeze(path, job):
    folder = 'kicks-'+job
    with tarfile.open(path) as a:
        def get(name):
            return a.extractfile(name).read()
        log = get(folder+'.log').decode().splitlines()
        source = get(folder+'/revision').decode().strip()
        require(source in log and log[-1] == 'COMPLETE '+job, 'completion')
        binary, = [s.split()[0] for s in log if s.endswith('  '+folder+'/sheet-force')]
        sums = {v:k for k,v in (s.split() for s in get('kicks.sha256').decode().splitlines())}
        require(all(f+': OK' in log for f in sums)
                and sha_from(get('kicks-input.json')) == sums['kicks-input.json'], 'inputs')
        workers = [json.loads(get(folder+'/'+str(i)+'.json')) for i in range(96)]
    return dict(job=job,source=source,binary=binary,files=sums,workers=workers)


def unpack(record, prior):
    tasks = records(STORE)
    sums = record['files']
    parent = 'layers-'+prior['job']+'/'
    require(prior['source']==record['source'] and prior['binary']==record['binary']
            and sums[parent+'sheet-force']==record['binary']
            and sums[parent+'revision']==sha_from((record['source']+'\n').encode())
            and all(sums[name] == sha(HERE/name) for name in FILES)
            and sums['kicks-input.json']==sha_from((json.dumps(tasks)+'\n').encode()),
            'release or input changed')
    raw = [None]*len(tasks)
    affinity = {}
    require(len(record['workers'])==96, 'worker count')
    for i,w in enumerate(record['workers']):
        require(w['rank']==i and w['binary']==record['binary']
                and len(w['raw'])==len(tasks[i::96]), 'worker identity')
        raw[i::96] = w['raw']
        affinity.setdefault(w['node'],set()).add(w['cpu'])
    require(len(affinity)==2 and all(len(c)==48 for c in affinity.values()), 'bindings')
    return iter(raw)


def field(name, n, rows, j, data):
    r = rows[j]
    last = j == len(rows)-1
    a,b = rows[j-1:j+1] if last else rows[j:j+2]
    mid = math.sqrt(a['a']*b['a'])
    drift = 2*(1/math.sqrt(a['a'])-1/math.sqrt(b['a']))
    inferred = []
    for i in range(n):
        half = (b[f'dm_x_{i}']-a[f'dm_x_{i}'])/drift
        if last:
            inferred.append((b[f'dm_q_{i}']-half)/(2*(math.sqrt(b['a'])-math.sqrt(mid))))
        else:
            inferred.append((half-a[f'dm_q_{i}'])/(2*(math.sqrt(mid)-math.sqrt(a['a']))))
    task = dict(n=n,name=name,step=j,early=False,last=last,a=r['a'],inferred=inferred,
                mesh=r['mesh_pair'],tree=r['tree'],pairs=int(r['covered']))
    check = compare(task,data)
    require(all(check['checks'].values()), (name,j,check))
    m,g,phi,*_ = zip(*(map(float,line.split()) for line in data.splitlines()[1:n+1]))
    q = [r[f'q_{i}'] for i in range(n)]
    p = [r[f'pressure_{i}'] for i in range(n)]
    k = [r[f'entropy_{i}'] for i in range(n)]
    grad = [.5*n*(phi[i-1]-phi[(i+1)%n]) for i in range(n)]
    energy = math.fsum(.5*w*v*v+u/(n*(GAMMA-1)) for w,v,u in zip(m,q,p))
    residual = {'gas_energy':abs(energy-r['gas_energy']),
                'entropy':max(abs(pi/(n*mi)**GAMMA-ki) for mi,pi,ki in zip(m,p,k)),
                'mass':max(abs(m[i]-r[f'rho_{i}']/n) for i in range(n))}
    residual.update({key:check[key] for key in ('balance','energy','particle','transverse')})
    return dict(m=m,q=q,p=p,k=k,g=g,phi=phi,grad=grad,a=r['a']), residual


def interval(n, x, y, row, active):
    a,b = x['a'],y['a']
    mid = math.sqrt(a*b)
    before, after = 2*(math.sqrt(mid)-math.sqrt(a)), 2*(math.sqrt(b)-math.sqrt(mid))
    potential = [.5*(a*u+b*v) for u,v in zip(x['phi'],y['phi'])]
    flux = [math.fsum(x['m'][j]-y['m'][j] for j in range(i+1)) for i in range(n)]
    faces = [f*(potential[i]-potential[(i+1)%n]) for i,f in enumerate(flux)]
    w = [.5*(faces[i-1]+faces[i]) for i in range(n)]

    def kinetic(i, source):
        d,e = before*x[source][i], after*y[source][i]
        return x['m'][i]*d*(x['q'][i]+.5*d)+y['m'][i]*e*(y['q'][i]-.5*e)

    t = [kinetic(i,'g') for i in range(n)]
    grad = [kinetic(i,'grad') for i in range(n)]
    residual = dict(boundary=max(abs(flux[-1]),abs(flux[n//2-1])),
                    transported=abs(math.fsum(map(abs,flux))-row['mass_transport']),
                    faces=abs(math.fsum(w)-row['face_work']),
                    source=abs(math.fsum(w if active else t)-row['gas_work']))
    thermal = [(u-v if active else 0.) for u,v in zip(w,t)]
    pre = [p-n*(GAMMA-1)*delta for p,delta in zip(y['p'],thermal)]
    require(min(pre)>0, 'nonpositive pre-kick pressure')
    changes = []
    for i in range(n):
        denom = (n*y['m'][i])**GAMMA
        factor = n*(GAMMA-1)/denom
        changes.append(dict(hydro=pre[i]/denom-x['k'][i], source=thermal[i]*factor,
                            face_minus_centered=(w[i]-grad[i])*factor,
                            centered_minus_kick=(grad[i]-t[i])*factor))
    return changes, residual, min(pre)


def analyze(name, n, rows, raw, overlap, worst):
    def collect(d):
        for k,r in d.items():
            require(math.isfinite(r) and r < (1e-7 if k=='particle' else 1e-10),
                    (name,j,k,r))
            worst[k] = max(worst.get(k,0.),r)
    active = name.startswith('face-')
    early = max(j for j,r in enumerate(rows) if r['a']<=.3125)
    low = (math.inf,0,0)
    min_pressure = math.inf
    increments = []
    snapshots = {}
    for j in range(len(rows)):
        data = next(raw)
        if (name,j) in overlap:
            require(data==overlap.pop((name,j)), (name,j,'overlap changed'))
        y,errors = field(name,n,rows,j,data)
        collect(errors)
        if j==0:
            initial = y['k']
        else:
            step,errors,p = interval(n,x,y,rows[j],active)
            collect(errors)
            min_pressure = min(min_pressure,p)
            increments.append(step)
            for i,inc in enumerate(step):
                low = min(low,(inc['source']/initial[i],j,i))
            if j in (1,early,len(rows)-1):
                i = min(range(n),key=lambda i:y['k'][i]/initial[i])
                gain = {k:math.fsum(s[i][k] for s in increments)/initial[i] for k in step[i]}
                ratio = y['k'][i]/initial[i]
                collect(dict(closure=abs(1+gain['hydro']+gain['source']-ratio)))
                if active:
                    collect(dict(split=abs(gain['face_minus_centered']+gain['centered_minus_kick']
                                           -gain['source'])))
                snapshots['first' if j==1 else 'early' if j==early else 'last'] = dict(
                    step=j, a=y['a'], plane=i, ratio=ratio, **gain)
        x = y
    return dict(states=len(rows), minimum_pre_kick=min_pressure, worst_source=list(low), **snapshots)


def audit(record):
    parent = json.loads(gzip.decompress((STORE/'layers.json.gz').read_bytes()))
    require(all(all(row['checks'].values()) for row in review(parent)), 'failed parent')
    overlap = {(r['name'],r['step']):obs['raw'] for r,obs in zip(prepare(STORE),parent['raw'])}
    raw = unpack(record,parent)
    worst = {}
    runs = {name:analyze(name,n,rows,raw,overlap,worst) for name,n,_,rows in histories(STORE)}
    require(not overlap and next(raw,None) is None,'unaccounted states')
    return dict(job=record['job'],binary=record['binary'],source=record['source'],
                states=sum(r['states'] for r in runs.values()),maxima=worst,runs=runs)


if __name__ == '__main__':
    dest = STORE/'kicks.json.gz'
    report = STORE/'kicks-summary.json'
    if len(sys.argv)>1:
        record = freeze(Path(sys.argv[1]),sys.argv[2])
    else:
        record = json.loads(gzip.decompress(dest.read_bytes()))
    result = audit(record)
    print(result['states'],result['maxima'])
    if len(sys.argv)>1:
        dest.write_bytes(gzip.compress(json.dumps(record,sort_keys=True,allow_nan=False).encode(),mtime=0))
        report.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    else:
        require(json.loads(report.read_bytes())==result,'summary changed')
    for name,row in result['runs'].items():
        if name.startswith('face-'):
            for stage in ('early','last'):
                s = row[stage]
                print(name,stage,s['plane'],*[round(s[k],5) for k in
                      ('ratio','hydro','source','face_minus_centered','centered_minus_kick')])
