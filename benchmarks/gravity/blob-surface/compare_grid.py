#!/usr/bin/env python3
"""Replay the three settings of the signed fixed-volume comparison."""

import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from check_surface import LIMIT, require
from spin import compare


HERE = Path(__file__).resolve().parent
SETTINGS = [(8, 16), (8, 32), (16, 32)]
NAMES = ['plus-gravity', 'minus-gravity', 'plus-control', 'minus-control']
RATIOS = ['mass_ratio', 'angular_ratio', 'specific_angular_ratio', 'magnetic_ratio']
FIELDS = [*RATIOS, 'inward', 'outward', 'polar_outward']


def digest(raw):
    return sha256(raw).hexdigest()


def read(folder, meta, name, n, steps):
    key = f'{n}-{steps}-{name}'
    job = meta['runs'][key]
    raw = (folder / f'{key}.txt').read_bytes()
    suffix = job['trailing_lfs_removed']
    arg = f'{name} {n} {steps}'
    cmd = (f'timeout 900 ./solver --spin-grid {arg} --surface record.faces > solver.txt && '
           f'timeout 900 python3 -B spin_grid.py {arg} solver.txt record.faces')
    require(job['return_code'] == 0 and job['args'] == ['bash', '-ec', cmd]
            and job['inputs']['solver'] == meta['binaries']['gas-blob']
            and job['cpu'] == job['threads'] == 1 and job['memory'] == '6Gi'
            and type(suffix) is int and 0 <= suffix <= 4
            and digest(raw) == job['archived_sha256']
            and digest(raw + b'\n'*suffix) == job['output_sha256'], f'{key}: job')
    for script in ('check_surface.py', 'spin.py', 'spin_grid.py'):
        require(job['inputs'][script] == digest((HERE/script).read_bytes()), f'{key}: {script}')
    data = json.loads(raw)
    require(data['schema'] == 'blob-spin-grid-v1' and data['name'] == name
            and (data['side'], data['steps']) == (n, steps)
            and data['dt'] == 1/(8*steps) and data['time'] == 1/8
            and data['limit'] == LIMIT and data['passed'] is True, f'{key}: run')
    for field in ('initial_sha256', 'stdout_sha256', 'sha256'):
        require(re.fullmatch('[a-f0-9]{64}', data[field]), f'{key}: {field}')
    core = data['regions']['core']
    require(core['cells'] == (n//4)**3 and core['boundary_faces'] == 6*(n//4)**2
            and data['regions']['offset']['cells'] == 12*(n//8)**3,
            f'{key}: fixed volumes')
    metrics = data['core']
    require(set(metrics) == set(FIELDS) and all(math.isfinite(x) for x in metrics.values()),
            f'{key}: diagnostics')
    for field, ratio in zip(('mass', 'lz', 'specific_lz', 'magnetic_energy'), RATIOS):
        initial, final = [core[k][field] for k in ('initial', 'final')]
        require(math.isclose(final/initial, metrics[ratio], rel_tol=1e-13), f'{key}: {ratio}')
    require(metrics['polar_outward'] == core['outward'][2], f'{key}: polar flow')
    return data


def delta(coarse, fine):
    return {f: fine[f]-coarse[f] for f in FIELDS}


def review(folder):
    meta = json.loads((folder/'provenance.json').read_text())
    rows, reflection, changes, failures = {}, {}, {}, []
    for n, steps in SETTINGS:
        key = f'{n}-{steps}'
        packet = {name: read(folder, meta, name, n, steps) for name in NAMES}
        rows[key] = packet
        reflection[key] = {}
        for case in ('control', 'gravity'):
            errors = compare(packet[f'plus-{case}']['core'], packet[f'minus-{case}']['core'])
            reflection[key][case] = errors
            if max(errors.values()) >= LIMIT:
                failures.append(f'{key} {case}: reflection')
        for sign in ('plus', 'minus'):
            if packet[sign+'-control']['initial_sha256'] != packet[sign+'-gravity']['initial_sha256']:
                failures.append(f'{key} {sign}: initial gas differs with gravity')
    for name in NAMES:
        a, b, c = [rows[f'{n}-{steps}'][name] for n, steps in SETTINGS]
        if a['initial_sha256'] != b['initial_sha256']:
            failures.append(f'{name}: initial gas differs with step size')
        previous = HERE / 'spin'
        faces = gzip.decompress((previous / f'{name}.faces.gz').read_bytes())
        if a['sha256'] != digest(faces):
            failures.append(f'{name}: original face ledger')
        if a['stdout_sha256'] != digest((previous / f'{name}.txt').read_bytes()):
            failures.append(f'{name}: original solver stdout')
        series = [item['core'] for item in (a, b, c)]
        domains = [item['regions']['core'] for item in (a, b, c)]
        signed = {k: [r['final'][k]-r['initial'][k] for r in domains]
                  for k in ('mass', 'lz', 'specific_lz', 'magnetic_energy')}
        directions = {k: [(v > 0) - (v < 0) for v in values] for k, values in signed.items()}
        changes[name] = dict(values=series, clock=delta(*series[:2]), grid=delta(*series[1:]),
                             final_minus_initial=signed, direction=directions,
                             same_direction={f: len(set(v)) == 1 for f, v in directions.items()})
    return dict(schema='blob-spin-grid-comparison-v1', settings=SETTINGS,
                binary=meta['binaries']['gas-blob'], passed=not failures, failures=failures,
                reflection=reflection, changes=changes)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    result = review(parser.parse_args().folder)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result['passed']))
