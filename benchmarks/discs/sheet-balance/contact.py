#!/usr/bin/env python3
"""Compare the two low-order fluxes over the registered transient."""

import argparse
import json
from pathlib import Path

from check import HERE, pilot, require
from grid import SIZES, differences, replay


def records(folder, key):
    """Native state and header fingerprints depend on the executable."""
    lines = (folder / f'{key}.txt').read_bytes().splitlines(keepends=True)
    return [line for line in lines[1:] if not line.startswith(b'STATE ')]


def compare(control, contact):
    old = HERE / 'grid'
    prior, base, trial = [json.loads((d / 'provenance.json').read_bytes())
                          for d in (old, control, contact)]
    binary = base['binaries']['sheet-stress']
    require(binary == trial['binaries']['sheet-stress'], 'different executables')
    cases = {}
    failed = []
    for name in pilot.PILOTS:
        for n in SIZES:
            key = f'{name}-{n}-128'
            args = (name, n, 128)
            replay(old, prior, *args)
            a = replay(control, base, *args)
            require(records(old, key) == records(control, key), f'{key}: control changed')
            b = replay(contact, trial, *args, contact=True)
            bad = [i for i, w in enumerate(a['windows']) if not w['stress_passed']]
            require(bad == ([3] if key == 'g2-32-128' else []) and a['cooling_passed'],
                    f'{key}: changed control verdict')
            for i, w in enumerate(b['windows']):
                if not (w['stress_passed'] and w['cooling_passed']):
                    failed.append(dict(case=key, start=i, stress_passed=w['stress_passed'],
                                       cooling_passed=w['cooling_passed']))
            cases[key] = dict(control=a, contact=b, contact_minus_control=differences(a, b))
    selected = cases['g2-32-128']
    old_window, new_window = [selected[k]['windows'][3] for k in ('control', 'contact')]
    return dict(passed=not failed, failed_windows=failed, executable_sha256=binary,
                default_failed_windows=[dict(case='g2-32-128', start=3)],
                reduced_magnitude={k: abs(new_window[k]) < abs(old_window[k])
                                   for k in ('blend_over_cooling', 'original_ratio')},
                later_stages_released=False, cases=cases)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('control', type=Path)
    parser.add_argument('contact', type=Path)
    args = parser.parse_args()
    result = compare(args.control, args.contact)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result['passed']))
