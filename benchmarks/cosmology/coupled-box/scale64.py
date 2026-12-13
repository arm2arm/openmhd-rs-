"""One fixed-grid growth control with streamed checkpoint integrity checks."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time

CASES64 = {
    'eps32-n64': ('mode', 64, 128, 8, 0, '--softening', 1/32),
    'eps64-n64': ('mode', 64, 128, 8, 0, '--softening', 1/64),
    'eps32-n64-half': ('mode', 64, 128, 16, 0, '--softening', 1/32),
}


REPEATS = {name.replace('-n64','-n32'): (cfg[0], 32, *cfg[2:])
           for name, cfg in CASES64.items()}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def checkpoint(path):
    left = path.stat().st_size - 32
    if left <= 0:
        raise ValueError('truncated checkpoint')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while left:
            block = stream.read(min(left, 1 << 20))
            if not block:
                raise ValueError('short checkpoint')
            h.update(block)
            left -= len(block)
        footer = stream.read()
    if h.digest() != footer:
        raise ValueError('checkpoint checksum')
    h.update(footer)
    return h.hexdigest()


def main():
    spec = json.loads(Path('case.json').read_bytes())
    raw = gzip.decompress(Path('coupled.gz').read_bytes())
    if (sha(raw) != spec['binary'] or sha(Path(__file__).read_bytes()) != spec['script']
            or spec['threads'] != 8):
        raise ValueError('unregistered solver, driver or team')
    exe = Path('solver').absolute()
    exe.write_bytes(raw)
    exe.chmod(0o700)
    env = dict(os.environ, RAYON_NUM_THREADS='8', OMP_NUM_THREADS='1',
               OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
    args = list(map(str, {**REPEATS, **CASES64}[spec['case']]))
    steps = Path('steps.csv')
    start = time.monotonic()
    with steps.open('xb') as data, Path('trace.txt').open('xb') as trace:
        subprocess.run([exe, '--threads', '8', *args], env=env, stdout=data,
                       stderr=trace, timeout=4800, check=True)
    report = dict(spec=spec, args=args, elapsed_s=time.monotonic()-start, restart=None,
                  peak_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                  steps=sha(steps.read_bytes()), middle=checkpoint(Path('middle.chk')),
                  end=checkpoint(Path('end.chk')))
    Path('run.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
