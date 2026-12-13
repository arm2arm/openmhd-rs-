"""Reconcile the time series, native restart and cold comparison at two sizes."""
import gzip
import json
from pathlib import Path
import sys
from crossing import CASES_CROSS, RESTART_CROSS
from review import build, CASES, RESTART, digest, HERE, outputs, read, reduction, require


def review(root):
    pins = build(root, 'sheet-8-192')
    pins.update(crossing=digest(HERE/'crossing.py'), protocol=digest(HERE/'CROSSING.md'))
    require(pins['source'].startswith('7e65652123'), 'unverified crossing revision')
    CASES.update(CASES_CROSS)
    RESTART.update(RESTART_CROSS)
    runs, histories = {}, {}
    for key in CASES_CROSS:
        folder = root/('c2-'+key)
        require(digest(folder/'stage/crossing.py') == pins['crossing'], 'crossing driver')
        runs[key] = reduction(root, key, pins, 8)
        out, _ = outputs(folder)
        histories[key] = (out/'steps.csv').read_text()
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'duplicated case')
    checks = dict(cases=all(all(v['checks'].values()) for v in runs.values()))
    refinement = {}
    for n in (8, 16):
        lo, hi = [runs[f'sheet-{n}-{j}']['sheet'] for j in (192, 384)]
        density = lo['final_peak']/hi['final_peak']-1
        a, b = lo['first_reversal'], hi['first_reversal']
        shift = None if a is None or b is None else a-b
        refinement[n] = dict(peak_change=density, reversal_shift=shift)
        checks[f'time_{n}'] = abs(density) < 0.03 and shift is not None and abs(shift) < 0.02
    return dict(passed=all(checks.values()), checks=checks, build=pins,
                runs=runs, refinement=refinement), histories


if __name__ == '__main__':
    source, dest = map(Path, sys.argv[1:])
    report, series = review(source)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    dest.with_suffix('.csv.json.gz').write_bytes(
        gzip.compress(json.dumps(series, sort_keys=True).encode(), mtime=0))
    for k, row in report['runs'].items():
        print(k, row['seconds'], row['sheet'], [c for c, v in row['checks'].items() if not v])
    print(report['refinement'], report['checks'])
    if not report['passed']:
        raise SystemExit(1)
