"""Restore a native C2 midpoint in a fresh directory, with immutable references."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

# These fields describe the interval just completed. At restore there is none.
RESET = {'energy_defect','expansion_work','face_work','gas_work','mass_transport',
         'face_error','kick_residual','cfl'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def verify(body, binary, digest):
    require(body[:16] == b'OPENMHD-RESTART\0' and body[104:136].hex() == binary
            and sha(body[:-32]) == body[-32:].hex() and sha(body) == digest,
            'wrong release or checkpoint')


def comparison(original, resumed, steps):
    old, new = original.splitlines(), resumed.splitlines()
    mid = steps//2
    require(len(old)==steps+2 and len(new)==steps-mid+2 and old[0]==new[0], 'history length or header')
    names = old[0].decode().split(',')
    first, restored = old[mid+1].split(b','),new[1].split(b',')
    require(len(names)==len(first)==len(restored) and len(set(names))==len(names)
            and RESET.issubset(names) and float(first[0])==mid, 'restored columns')
    return dict(midpoint=all((float(b)==0 if key in RESET else a==b)
                            for key,a,b in zip(names,first,restored)),
                tail=new[2:]==old[mid+2:], rows=len(new)-2)


def main():
    spec = json.loads(Path('case.json').read_bytes())
    raw = gzip.decompress(Path('coupled.gz').read_bytes())
    middle = gzip.decompress(Path('middle.chk.gz').read_bytes())
    reference = Path('original.csv').read_bytes()
    require(sha(raw)==spec['binary'] and sha(Path(__file__).read_bytes())==spec['script']
            and sha(reference)==spec['history'] and spec['threads']==8,'changed inputs')
    verify(middle,spec['binary'],spec['midpoint'])
    require(not any(Path(p).exists() for p in ('solver','middle.chk','end.chk','resumed.csv','trace.txt')),
            'use a fresh directory')
    Path('solver').write_bytes(raw)
    Path('solver').chmod(0o700)
    Path('middle.chk').write_bytes(middle)
    env = dict(os.environ,RAYON_NUM_THREADS='8',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',
               OPENBLAS_NUM_THREADS='1')
    start = time.monotonic()
    with Path('resumed.csv').open('xb') as data, Path('trace.txt').open('xb') as log:
        subprocess.run(['./solver','--threads','8',*spec['config'],'resume','middle.chk'],
                       env=env,stdout=data,stderr=log,check=True,timeout=4800)
    elapsed = time.monotonic()-start
    resumed = Path('resumed.csv').read_bytes()
    end = Path('end.chk').read_bytes()
    verify(end,spec['binary'],spec['final'])
    result = comparison(reference,resumed,int(spec['config'][3]))
    result.update(seconds=elapsed,spec=spec,resumed=sha(resumed),end=sha(end))
    Path('run.json').write_text(json.dumps(result,allow_nan=False,indent=2)+'\n')
    require(result['midpoint'] and result['tail'] and Path('middle.chk').read_bytes()==middle,
            'restore comparison failed')


if __name__ == '__main__':
    main()
