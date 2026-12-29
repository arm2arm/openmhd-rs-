#!/usr/bin/env python3
"""Replay the scaled heat bound on the previous unscaled BEFORE records."""

import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / 'entropy-viscosity'
sys.path.insert(0, str(OLD))
import check_viscosity as baseline


def replay():
    saved = json.loads((OLD / 'results.json').read_text())
    actual = baseline.review(OLD / 'rows')
    baseline.require(actual == saved and actual['physical_pass'], 'baseline changed')
    output = {}
    for key, row in actual['cases'].items():
        policy, side, _ = key.split('-')
        body = (OLD / 'rows' / (key + '.visc')).read_text()
        dt = float(body.splitlines()[0].split()[3])
        states, *_ = baseline.parse(body, policy, int(side), dt)
        planes, _, updates, _ = baseline.project(states)
        terms = []
        for state, plane, change in zip(states, planes, updates):
            b = change[1]**2 / (2 * state[0])
            a = plane[-1] + b
            d = plane[2]
            baseline.require(a >= 2*b and a - b >= d and d >= 0, 'certificate')
            root = 2*d / (a + math.sqrt(a*a - 4*b*d)) if d else 0
            terms.append((a, b, d, root))
        scale = max(t[3] for t in terms)
        heat = [scale * (a - scale*b) for a, b, _, _ in terms]
        baseline.require(0 <= scale <= 1 and all(h + 1e-14 >= t[2] for h, t in zip(heat, terms)),
                         'scaled heat')
        total = math.fsum(heat)
        output[key] = dict(common_scale=scale, required=row['required_heat'],
                           scaled_heat=total, full_heat=row['dissipated'],
                           heat_fraction=total / row['dissipated'])
    return output


if __name__ == '__main__':
    print(json.dumps(replay(), indent=2, allow_nan=False))
