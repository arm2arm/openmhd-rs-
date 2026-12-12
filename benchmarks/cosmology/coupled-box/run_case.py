"""One independent coupled-box control on the verified REANA executable."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

# Case, side count per species, force mesh, number of intervals, opening angle.
STATIC = {
    'uniform': ('uniform', 8, 32, 4, 0),
    'offset-coarse': ('offset', 8, 32, 4, 0),
    'offset': ('offset', 8, 32, 8, 0),
    'offset-fine': ('offset', 8, 32, 16, 0),
    'offset-pm': ('offset', 8, 48, 8, 0),
    'offset-tree': ('offset', 8, 32, 8, 0.3),
    'offset-spatial': ('offset', 16, 32, 8, 0),
    'offset-spatial-half': ('offset', 16, 32, 16, 0),
    'offset-spatial-pm': ('offset', 16, 48, 8, 0),
}
EXPANDING = {
    'expansion': ('expansion', 8, 32, 8, 0),
    'mode': ('mode', 8, 32, 8, 0),
    'mode-half': ('mode', 8, 32, 16, 0),
    'mode-spatial': ('mode', 16, 32, 8, 0),
    'warm': ('warm', 8, 32, 16, 0),
    'warm-half': ('warm', 8, 32, 32, 0),
    'warm-spatial-safe': ('warm', 16, 32, 32, 0),
    'warm-spatial-half': ('warm', 16, 32, 64, 0),
}
CASES = {**STATIC, **EXPANDING}
RESTART = {'offset', 'mode', 'warm'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run():
    spec = json.loads(Path('case.json').read_bytes())
    raw = gzip.decompress(Path('coupled.gz').read_bytes())
    if sha(raw) != spec['binary'] or sha(Path(__file__).read_bytes()) != spec['script']:
        raise ValueError('unknown executable or driver')
    name = spec['case']
    args = list(map(str, CASES[name]))
    Path('solver').write_bytes(raw)
    Path('solver').chmod(0o755)
    before = time.monotonic()
    report = dict(spec=spec, args=args, restart=None)

    def invoke(threads, csv, *more):
        env = dict(os.environ, RAYON_NUM_THREADS=str(threads), OMP_NUM_THREADS='1',
                   OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
        with Path(csv).open('wb') as stream, Path('trace.txt').open('ab') as log:
            proc = subprocess.run(['./solver', '--threads', str(threads), *args, *more],
                                  env=env, stdout=stream, stderr=log, timeout=1100)
        if proc.returncode:
            raise RuntimeError(f'{name} failed, see trace.txt')
        return Path(csv).read_bytes().splitlines()

    rows = invoke(spec['threads'], 'steps.csv')
    report['elapsed_s'] = time.monotonic() - before
    for part in ('middle', 'end'):
        data = Path(part + '.chk').read_bytes()
        if sha(data[:-32]) != data[-32:].hex():
            raise ValueError('native checkpoint digest')
        report[part] = sha(data)
    if name in RESTART:
        other = invoke(1, 'restart.csv', 'resume', 'middle.chk')
        mid = CASES[name][3] // 2
        report['restart'] = dict(threads=1, end=sha(Path('end.chk').read_bytes()),
                                 equal_rows=other[0] == rows[0] and other[2:] == rows[mid+2:],
                                 count=len(other)-2)
    report['steps'] = sha(Path('steps.csv').read_bytes())
    Path('run.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')


if __name__ == '__main__':
    run()
