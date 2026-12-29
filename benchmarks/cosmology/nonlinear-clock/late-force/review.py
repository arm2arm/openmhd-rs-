#!/usr/bin/env python3
"""Verify nine native TSC tables and reduce the fixed-time Ewald and grid comparisons."""

import argparse
import gzip
import io
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
SOFT = HERE.parent / 'softening'
sys.path.insert(0, str(SOFT))

from ewald import BOX, G, PARTICLES, SPLITS, TARGETS, read_catalogue, tail_bound
from mesh_case import CASES, SHIFTS, SIDES, command
from softening_case import BINARY, REVISION, SOURCE, arguments, sha


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verified(logs, key, args, inputs, cpu, memory):
    meta = json.loads((logs / 'provenance.json').read_text())
    row = meta['runs'][key]
    data = (logs / (key + '.txt')).read_bytes()
    require(row['return_code'] == 0 and row['args'] == args and row['inputs'] == inputs
            and row['cpu'] == row['threads'] == cpu and row['memory'] == memory
            and sha(data) == row['archived_sha256']
            and sha(data + b'\n' * row['trailing_lfs_removed']) == row['output_sha256'],
            f'{key}: changed input, run or log')
    return json.loads(data)


def reference(logs, alpha, catalogue):
    ids, mass, x = catalogue
    key = f'ewald-{alpha}'
    args = ['timeout', '900', 'python3', '-B', 'ewald.py', str(alpha)]
    inputs = {'initial.csv': SOURCE, 'ewald.py': sha((HERE / 'ewald.py').read_bytes())}
    report = verified(logs, key, args, inputs, 1, '4Gi')
    modes = SPLITS[alpha]
    bound = report['tail_bound_normalized']
    require(report['schema'] == 'openmhd-c1-late-ewald-v1'
            and report['source_sha256'] == SOURCE and report['particles'] == PARTICLES
            and report['a'] == 1 and report['box'] == BOX and report['gravitational_constant'] == G
            and report['softening'] == 0.01 and report['spline_radius'] == 2.8 * 0.01
            and report['split'] == dict(alpha_times_box=alpha, reciprocal_cube=modes)
            and 0 <= bound < 1e-10 and math.isclose(bound, tail_bound(alpha, modes), rel_tol=1e-12)
            and report['target_indices'] == TARGETS.tolist()
            and report['g_unit'] == G * math.fsum(mass) / BOX**2, f'{key}: geometry or split')
    rows = report['records']
    require(len(rows) == len(TARGETS) and [r['id'] for r in rows] == ids[TARGETS].tolist()
            and np.array_equal([r['position'] for r in rows], x[TARGETS]), f'{key}: target census')
    near = min(r['minimum_distance'] for r in rows)
    count = sum(r['overlap_count'] for r in rows)
    require(0 < near == report['minimum_target_distance'] and count == report['overlap_count']
            and all(math.isfinite(r['minimum_distance']) and r['overlap_count'] >= 0
                    and (r['minimum_distance'] < 2.8 * 0.01) == (r['overlap_count'] > 0) for r in rows),
            f'{key}: support census')
    return np.array([row['force'] for row in rows]), (near, count)


def capture(logs, native, key, catalogue):
    ids, mass, positions = catalogue
    inputs = {'solver': BINARY, 'initial.csv': SOURCE,
              'softening_case.py': sha((SOFT / 'softening_case.py').read_bytes())}
    if key == 'eps010':
        solver = arguments(key)
        script = 'softening_case.py'
        logs = SOFT / 'logs'
    else:
        script = 'mesh_case.py'
        inputs[script] = sha((HERE / script).read_bytes())
        solver = command(key)
    item = verified(logs, key, ['python3', '-B', script, key], inputs, 8, '20Gi')
    require(item['case'] == key and item['revision'] == REVISION and item['initial'] == SOURCE
            and item['binary'] == BINARY and item['command'] == solver, f'{key}: wrong command')
    packet = (native / (key + '.csv.gz')).read_bytes()
    require(sha(packet) == item['packet'], f'{key}: packet hash')
    raw = gzip.decompress(packet)
    require(sha(raw) == item['raw'], f'{key}: native digest')
    stream = io.BytesIO(raw)
    require(stream.readline() == b'id,mass,x,y,z,gx,gy,gz\n', f'{key}: header')
    data = np.loadtxt(stream, delimiter=',', dtype=np.float64)
    require(data.shape == (PARTICLES, 8) and np.isfinite(data).all()
            and np.array_equal(data[:, 0], ids) and np.array_equal(data[:, 1], mass),
            f'{key}: inventory')
    side, shift = CASES.get(key, (512, SHIFTS['origin']))
    x = data[:, 2:5]
    delta = x - positions - np.array(shift, dtype=float) * (BOX / side)
    delta -= BOX * np.rint(delta / BOX)
    require(np.all(x >= 0.) and np.all(x < BOX) and np.max(np.abs(delta)) < 1e-11,
            f'{key}: displacement')
    return data[:, 5:].copy(), item['raw']


def metrics(field, reference, limit):
    require(field.shape == reference.shape and field.shape[1] == 3 and np.isfinite(field).all()
            and np.isfinite(reference).all(), 'force shape or finiteness')
    x2 = float(np.sum(field * field))
    r2 = float(np.sum(reference * reference))
    require(min(x2, r2) > 0, 'zero force norm')
    cross = float(np.sum(field * reference))
    error = np.linalg.norm(field - reference, axis=1) / math.sqrt(r2 / len(reference))
    relative = math.sqrt(float(np.mean(error**2)))
    return dict(relative_rms=relative, response=cross / r2, coherence=cross / math.sqrt(x2 * r2),
                normalized_error_p50_p95_p99_max=np.quantile(error, [0.5, 0.95, 0.99, 1.]).tolist(),
                limit=limit, passed=relative <= limit)


def review(initial, logs, native):
    catalogue = read_catalogue(initial)
    r4, support = reference(logs, 4, catalogue)
    r6, other = reference(logs, 6, catalogue)
    require(support == other, 'different target support')
    agreement = metrics(r4, r6, 2e-9)
    out = dict(ewald=agreement, nearest=support[0], overlaps=support[1],
               source=SOURCE, binary=BINARY, target_ids=catalogue[0][TARGETS].tolist())
    groups = {key: {} for key in ('translations', 'grids', 'reference')}
    samples, raw, origins = {}, {}, {}
    for side in SIDES:
        for phase in SHIFTS:
            key = f'{side}-{phase}'
            source = 'eps010' if key == '512-origin' else key
            field, raw[key] = capture(logs, native, source, catalogue)
            if phase == 'origin':
                origins[side] = field
            else:
                limit = 1e-8 if phase == 'whole' else 0.02
                groups['translations'][key] = metrics(field, origins[side], limit)
            vectors = field[TARGETS]
            samples[key] = vectors.tolist()
            if agreement['passed']:
                for alpha, ref in [(4, r4), (6, r6)]:
                    groups['reference'][f'{key}-a{alpha}'] = metrics(vectors, ref, 0.05)
    for i, side in enumerate(SIDES):
        for finer in SIDES[i+1:]:
            groups['grids'][f'{side}-{finer}'] = metrics(origins[side], origins[finer], 0.05)
    passed = agreement['passed'] and all(row['passed'] for group in groups.values()
                                         for row in group.values())
    out.update(**groups, samples=samples, native_sha256=raw, passed=passed)
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('initial', 'logs', 'native'):
        parser.add_argument(name, type=Path)
    options = parser.parse_args()
    result = review(options.initial, options.logs, options.native)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result['passed']))
