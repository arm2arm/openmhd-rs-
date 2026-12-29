#!/usr/bin/env python3
"""Reconstruct the initial spin and compare core budgets from mirrored cloud runs."""

import argparse
import gzip
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path

from check_surface import DEFAULT, GUIDE, LIMIT, link_stdout, read_case, require


def initial(i, sign, grid=DEFAULT):
    r = grid.arms[i]
    dx = 1 / (2 * grid.n * math.sqrt(3))
    radius = 3 / 8
    nodes = (tuple(x + u * dx for x, u in zip(r, corner))
             for corner in product((-1, 1), repeat=3))
    excess = math.fsum(max(0., 1 - (math.hypot(*p) / radius)**2)**3 for p in nodes) / 4
    mass = (1 + excess) * grid.volume
    omega = sign * max(0., 1 - (math.hypot(*r) / radius)**2)**2 / 2
    velocity = (-r[1] * omega, r[0] * omega, 0.)
    energy = grid.volume * (0.1 / (5 / 3 - 1) + GUIDE**2 / 2) + mass * math.hypot(*velocity)**2 / 2
    return (mass, *(mass * v for v in velocity), energy)


def seed(i, cell, sign, grid=DEFAULT):
    expected = initial(i, sign, grid)
    require(max(abs(x - y) for x, y in zip(expected, cell.q)) < 1e-14
            and cell.b == (0., 0., GUIDE), f'wrong rotating seed at {i}')


def single(folder, spin, case, job):
    sign = 1 if spin == 'plus' else -1
    key = f'{spin}-{case}'
    path = folder / (key + '.faces.gz')
    log = folder / (key + '.txt')
    with gzip.open(path, 'rt', encoding='ascii') as stream:
        result, values = read_case(stream, case, spin=spin,
                                   seed_check=lambda i, cell: seed(i, cell, sign))
    lines = link_stdout(log, key, result, prefix='spin')
    require(job['return_code'] == 0 and result['stdout_sha256'] == job['archived_sha256']
            and job['faces_sha256'] == sha256(path.read_bytes()).hexdigest(), f'{key}: digests')
    failures = diagnostics(result, lines, sign, key)
    require(not failures, f'{key}: {failures}')
    return result, values


def diagnostics(result, lines, sign, key, grid=DEFAULT):
    """Apply the original single-run checks and retain the seven reflection statistics."""
    scalars = {k: float(v) for k, v in lines.items() if k != 'case'}
    require(all(math.isfinite(x) for x in scalars.values()) and scalars['steps'] == grid.steps
            and scalars['side'] == grid.n and scalars['dt'] == grid.dt and scalars['time'] == grid.steps * grid.dt
            and scalars['guide_bz'] == GUIDE and min(scalars['min_density'], scalars['min_pressure']) > 0,
            f'{key}: time, sign or field')
    failures = []
    for metric in ('relative_mass_error', 'relative_momentum_error', 'relative_kick_work_error',
                   'relative_energy_work_error', 'relative_mean_drift'):
        if not abs(scalars[metric]) < LIMIT:
            failures.append(metric)
    if not result['max_cell_step_residual'] < LIMIT:
        failures.append('max_cell_step_residual')
    for region, row in result['regions'].items():
        for label in ('max_step_residual', 'cumulative_residual'):
            for quantity, error in row[label].items():
                if not error < LIMIT:
                    failures.append(f'{region}.{label}.{quantity}')
    core = result['regions']['core']
    opening = core['initial']
    end = core['final']
    require(sign * opening['angular'][2] > 0, f'{key}: angular sign')
    result['core'] = dict(mass_ratio=end['conserved'][0] / opening['conserved'][0],
                          angular_ratio=end['angular'][2] / opening['angular'][2],
                          specific_angular_ratio=(end['angular'][2] / opening['angular'][2]
                                                  * opening['conserved'][0] / end['conserved'][0]),
                          magnetic_ratio=core['magnetic_energy_ratio'],
                          inward=math.fsum(core['inward']), outward=math.fsum(core['outward']),
                          polar_outward=core['outward'][2])
    result['measured'] = scalars
    return failures


def compare(plus, minus):
    # Both ratios divide by the signed initial angular momentum.
    return {k: abs(v - minus[k]) for k, v in plus.items()}


def review(folder):
    meta = json.loads((folder / 'provenance.json').read_text())
    cases, pairs, seeds = {}, {}, {}
    for case in ('control', 'gravity'):
        for spin in ('plus', 'minus'):
            key = f'{spin}-{case}'
            job = meta['runs'][key]
            require(job['inputs']['solver'] == meta['binaries']['gas-blob'], 'different executable')
            cases[key], sample = single(folder, spin, case, job)
            if case == 'control':
                seeds[spin] = sample
            else:
                require(sample == seeds[spin], f'{key}: gravity changed the initial state')
        pairs[case] = compare(cases['plus-' + case]['core'], cases['minus-' + case]['core'])
    passed = all(max(row.values()) < LIMIT for row in pairs.values())
    return dict(passed=passed, reflection_errors=pairs, cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    output = review(parser.parse_args().directory)
    print(json.dumps(output, indent=2, allow_nan=False))
    raise SystemExit(int(not output['passed']))
