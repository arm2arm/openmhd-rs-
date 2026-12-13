"""One independent chunk of the sealed plane inputs for each Newton CPU."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess

rank = int(os.environ['SLURM_PROCID'])
cpus = list(os.sched_getaffinity(0))
if len(cpus)!=1 or int(os.environ['SLURM_NTASKS'])!=96:
    raise ValueError('task layout')
tasks = json.loads(Path('volumes-input.json').read_bytes())[rank::96]
dest = Path('volumes-'+os.environ['SLURM_JOB_ID'])
path = dest/'sheet-force'
raw = subprocess.check_output([str(path),'--volumes'],input=('\n'.join(tasks)+'\n').encode(),
                              timeout=120).decode().splitlines()
if len(raw)!=len(tasks):
    raise ValueError('missing states')
result = dict(rank=rank, node=socket.gethostname().split('.')[0], cpu=cpus[0],
              binary=hashlib.sha256(path.read_bytes()).hexdigest(),raw=raw)
(dest/f'{rank}.json').write_text(json.dumps(result,allow_nan=False))
