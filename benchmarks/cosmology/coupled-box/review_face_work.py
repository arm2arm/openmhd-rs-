"""Measure the source difference without correcting the observed residual."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys
from face_work import WORK, RESUME
from review import build, CASES, RESTART, digest, HERE, outputs, read, reduction, require


def stopped(folder, key, pins, cases=WORK):
    """Preserve the accepted prefix of each rejected trial, without guessing a cause."""
    state = folder/'state'
    terminal = read(state/'terminal.json')
    inputs = read(state/'inputs.json')
    stage = folder/'stage'
    require(terminal['status'] == 'failed' and terminal['id'] == inputs['uuid'] ==
            read(state/'id.json')['uuid'] and not (state/'result.json').exists()
            and read(stage/'case.json') == dict(pins,case=key,threads=8)
            and all(digest(stage/k) == v['sha256'] and (stage/k).stat().st_size == v['bytes']
                    for k,v in inputs['files'].items()), 'failed input provenance')
    from run_case import sha
    require(digest(stage/'case.py') == pins['script']
            and sha(gzip.decompress((stage/'coupled.gz').read_bytes())) == pins['binary'],
            'failed binary or script')
    msg = (folder/'trace.txt').read_text().strip()
    require('primitive state requires finite values, positive density and pressure' in msg
            and '-sheet-' in key and cases[key][0] == 'crossing', 'unrecognized failure')
    csv_file = folder/'steps.csv'
    text = csv_file.read_text()
    rows = [{k: float(v) for k,v in r.items()} for r in csv.DictReader(text.splitlines())]
    _, n, _, steps, *_ = cases[key]
    require(1 < len(rows) <= steps and all(i == r['step'] and
            abs(r['a']-.25*2.5**(i/steps)) < 1e-14 and min(r['min_p'],r['min_rho']) > 0
            and 0 <= r['cfl'] <= 1 and all(math.isfinite(x) for x in r.values())
            for i,r in enumerate(rows)), 'accepted prefix')
    # A uniform initial K and convex rho^gamma give a lower bound on
    # thermal energy if entropy does not decrease. Use plane means so
    # transverse structure can only raise the true bound.
    k0 = min(rows[0][f'entropy_{i}'] for i in range(n))
    last = rows[-1]
    pressure = math.fsum(last[f'pressure_{i}'] for i in range(n))
    bound = k0*math.fsum(last[f'rho_{i}']**(5/3) for i in range(n))
    minimum = min(range(n//2), key=lambda i: last[f'entropy_{i}'])
    return dict(workflow=terminal['id'], config=list(map(str,cases[key])), status='failed',
                error=msg, trace_sha256=digest(folder/'trace.txt'), steps_sha256=digest(csv_file),
                last_step=len(rows)-1, last_a=last['a'], min_pressure=last['min_p'],
                min_entropy_column_left=minimum, min_entropy_ratio=last[f'entropy_{minimum}']/k0,
                thermal_over_bound=pressure/bound,
                work_l1=math.fsum(abs(r['gas_work']-r['face_work']) for r in rows),
                normalized_end_defect=math.fsum(r['energy_defect'] for r in rows)/rows[0]['gas_energy'],
                checks=dict(complete=False)), text


def review(root):
    reference = HERE.parents[2]/'tests/reference/c2_coupled_box/7e65652123/crossing.json'
    prior = read(reference)
    pins = build(root, 'face-uniform')
    pins.update(crossing=digest(HERE/'crossing.py'), experiment=digest(HERE/'face_work.py'),
                protocol=digest(HERE/'FACE_WORK.md'))
    require(pins['source'].startswith('787eb7e4e3') and prior['passed'], 'work version')
    CASES.update(WORK)
    RESTART.update(RESUME)
    runs, histories = {}, {}
    for key in WORK:
        folder = root/('c2-'+key)
        require(digest(folder/'stage/crossing.py') == pins['crossing']
                and digest(folder/'stage/face_work.py') == pins['experiment'], 'work driver')
        if read(folder/'state/terminal.json')['status'] == 'failed':
            runs[key], histories[key] = stopped(folder, key, pins)
            continue
        row = reduction(root, key, pins, 8)
        out, _ = outputs(folder)
        histories[key] = (out/'steps.csv').read_text()
        entries = list(csv.DictReader(histories[key].splitlines()))
        row['work_l1'] = math.fsum(abs(float(r['gas_work'])-float(r['face_work'])) for r in entries)
        method, original = key.split('-',1)
        if method == 'old':
            row['checks']['legacy'] = row['steps_sha256'] == prior['runs'][original]['steps_sha256']
        else:
            row['checks']['face_source'] = row['work_l1'] < 1e-11
            if 'sheet' in row:
                base = prior['runs'][original]
                row['defect_ratio'] = row['raw_energy_fraction']/base['raw_energy_fraction']
                row['checks']['defect'] = row['defect_ratio'] < 0.1
        runs[key] = row
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'duplicated case')
    checks = dict(cases=all(all(v['checks'].values()) for v in runs.values()))
    refinement = {}
    for n in (8,16):
        if any('sheet' not in runs[f'face-sheet-{n}-{j}'] for j in (192,384)):
            checks[f'time_{n}'] = False
            refinement[n] = None
            continue
        lo, hi = [runs[f'face-sheet-{n}-{j}']['sheet'] for j in (192,384)]
        density = lo['final_peak']/hi['final_peak']-1
        a, b = lo['first_reversal'], hi['first_reversal']
        shift = None if a is None or b is None else a-b
        refinement[n] = dict(peak_change=density, reversal_shift=shift)
        checks[f'time_{n}'] = abs(density) < 0.03 and shift is not None and abs(shift) < 0.02
    return dict(passed=all(checks.values()), checks=checks, build=pins,
                baseline=digest(reference), runs=runs, refinement=refinement), histories


if __name__ == '__main__':
    source, dest = map(Path, sys.argv[1:])
    report, series = review(source)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    dest.with_suffix('.csv.json.gz').write_bytes(
        gzip.compress(json.dumps(series, sort_keys=True).encode(), mtime=0))
    for k, row in report['runs'].items():
        print(k, row.get('seconds'), row['work_l1'], row.get('defect_ratio'),
              [c for c, v in row['checks'].items() if not v])
    print(report['refinement'], report['checks'])
    if not report['passed']:
        raise SystemExit(1)
