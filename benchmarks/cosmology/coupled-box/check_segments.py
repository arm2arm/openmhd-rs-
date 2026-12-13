"""Fresh-process C2 rolling restart with different MPICH rank counts."""
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ARGS = ['mode','8','32','8','0']
ENV = dict(os.environ, RAYON_NUM_THREADS='1', OMP_NUM_THREADS='1',
           OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def evolve(exe, directory, ranks, start, stop, extra):
    directory.mkdir()
    cmd = (['mpiexec','-launcher','fork','-n',str(ranks),'-errfile-pattern','rank-%r',
            str(exe),'1'] if ranks else [str(exe),'serial'])
    raw = subprocess.check_output(cmd+ARGS+extra,cwd=directory,env=ENV,timeout=240)
    rows = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(raw.decode().splitlines())]
    require([r['step'] for r in rows]==list(range(start,stop+1)), 'wrong clock')
    for r in rows:
        require(all(map(math.isfinite,r.values())) and min(r['min_p'],r['min_rho'])>0
                and 0<=r['cfl']<=1 and r['net_force']<1e-10 and r['momentum']<1e-10,
                'invalid gas or force')
    calls = []
    for i in range(ranks):
        log = (directory/f'rank-{i}').read_text().splitlines()
        data, = [s.split() for s in log if s.startswith('COUPLED ')]
        require(list(map(int,data[1:4]))==[i,ranks,1] and int(data[6])==len(rows),'rank layout')
        calls.append(data)
    if ranks:
        require(sum(int(c[5]) for c in calls)==sum(r['covered'] for r in rows),'pair coverage')
    files = {}
    for p in directory.glob('*.chk'):
        body = p.read_bytes()
        require(body[104:136].hex()==sha(exe.read_bytes()) and sha(body[:-32])==body[-32:].hex(),
                'bad checkpoint')
        files[p.name] = sha(body)
    require(set(files)==({'restart.chk'} if stop==3 else {'middle.chk','restart.chk','end.chk'}),
            'wrong output files')
    return dict(ranks=ranks,calls=calls,trace=raw.decode(),files=files)


def check(exe, base):
    cadence = ['--checkpoint-steps','3']
    reference = evolve(exe,base/'reference',0,0,8,cadence)
    first = evolve(exe,base/'first',2,0,3,['--checkpoint-steps','2','--stop-at-step','3'])
    saved = base/'first/restart.chk'
    last = evolve(exe,base/'last',4,3,8,cadence+['resume',str(saved)])
    require(sha(saved.read_bytes())==first['files']['restart.chk'],'changed input')
    differences = {}
    for name,step in [('middle.chk',4),('restart.chk',6),('end.chk',8)]:
        cmd = [str(exe),'compare',*ARGS,str(base/'reference'/name),str(base/'last'/name)]
        label,t,g,p = subprocess.check_output(cmd,env=ENV,timeout=60).decode().split()
        require(label=='COMPARE' and int(t)==step and 0<=float(g)<=1e-10 and 0<=float(p)<=1e-10,
                'state comparison')
        differences[name] = dict(step=step,gas=float(g),dm=float(p))
    return dict(binary=sha(exe.read_bytes()),script=sha(Path(__file__).read_bytes()),config=ARGS,
                reference=reference,first=first,last=last,differences=differences)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as work:
        result = check(Path(sys.argv[1]).resolve(), Path(work))
    Path(sys.argv[2]).write_text(json.dumps(result,allow_nan=False,indent=2)+'\n')
    print(result['differences'])
