"""One controlled change of the reconstruction on the same live layer problem."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

from infall import CASES, checked, join, require, sha, validate


def main():
    rank = int(os.environ['SLURM_PROCID'])
    phase = sys.argv[1]
    require(phase in ('drift','stop','finish') and int(os.environ['SLURM_NTASKS'])==4,'phase')
    n,count,stop = CASES[rank]
    root = Path('linear-'+os.environ['SLURM_JOB_ID']).resolve()
    exe = root/'sheet-force'
    identity = sha(exe.read_bytes())
    folder = root/f'{n}-{count}'
    folder.mkdir(exist_ok=True)
    spec = dict(rank=rank,cpus=sorted(os.sched_getaffinity(0)),node=socket.gethostname().split('.')[0],
                case=CASES[rank],phase=phase,binary=identity)
    require(len(spec['cpus'])==24,'affinity')

    def invoke(label,threads,extra):
        d = folder/label
        d.mkdir()
        options = [] if label=='drift' else ['--limited-linear']
        cmd = [str(exe),'--infall','--threads',str(threads),*options,str(n),str(count),'0.0625',*extra]
        start=time.monotonic()
        with (d/'steps.csv').open('xb') as data,(d/'stderr').open('xb') as log:
            proc=subprocess.run(cmd,cwd=d,env=dict(os.environ,RAYON_NUM_THREADS=str(threads)),
                                stdout=data,stderr=log,timeout=500)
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
                replay=invoke('midpoint',1,['resume',str(folder/'stop/middle.chk')])
                require(spec['midpoint_files']['end.chk']==spec['finish_files']['end.chk']
                        and replay.splitlines()[2:]==text.splitlines()[count//2+2:],'restart')
        else:
            text=invoke(phase,24,cadence+['--stop-at-step',str(stop)])
            require(set(spec[phase+'_files'])=={'middle.chk','restart.chk'},'stop inventory')
            if phase=='drift':
                pins=json.loads(Path('linear-prefixes.json').read_bytes())
                require(spec['drift_csv']==pins[folder.name], 'default changed')
                cmd=[str(exe),'--infall','--threads','1','--limited-linear',str(n),str(count),
                     '0.0625','resume',str(folder/'drift/restart.chk')]
                proc=subprocess.run(cmd,cwd=folder,env=dict(os.environ,RAYON_NUM_THREADS='1'),
                                    capture_output=True,timeout=120)
                require(proc.returncode!=0 and b'wrong coupled clock or reconstruction' in proc.stderr,
                        'wrong profile accepted or wrong error')
                spec['wrong_profile']=proc.stderr.decode().strip()
        spec['checks']=validate(text,rank,phase=='finish')
        require(spec['checks']['passed'],'history failed')
        print(rank,phase,spec['checks'],flush=True)
    finally:
        (folder/(phase+'.json')).write_text(json.dumps(spec,allow_nan=False))


if __name__ == '__main__':
    main()
