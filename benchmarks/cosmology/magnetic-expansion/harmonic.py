#!/usr/bin/env python3
"""Compare the harmonic arithmetic on both sides of the reset/continuation split."""

import argparse
import json
from pathlib import Path

from check import CASES, check, records, relative_difference, require
from native import comparison, sources, verified


def wave(folder, name):
    path = verified(folder, name, 'magnetic_expansion')
    report, fields = check(folder, name, spec=CASES['alfven_8'])
    budget = [v for _, v in records(path, name, ('EXPAND ',))]
    require(report['wave_pass'] and len(budget) == 16, f'{name}: wave limits')
    return fields, budget


def difference(left, right):
    (x, exact), a = left
    (y, _), b = right
    changes = list(map(relative_difference, x, y, exact))
    row_error = max(abs(u-v) for row1, row2 in zip(a, b) for u, v in zip(row1, row2))
    return dict(relative_wave=changes, max_row_change=row_error,
                within_limits=max(changes) < 1e-8 and row_error < 1e-10)


def analyze(folder):
    here = Path(__file__).resolve().parent
    original = wave(here / 'followup', 'alfven_8')
    previous = wave(here / 'native', 'native_alfven_8')
    require(not difference(previous, original)['within_limits'], 'missing earlier failure')
    reset = wave(folder, 'alfven_8')
    ratio = wave(folder, 'reset_ratio_alfven_8')
    native = wave(folder, 'native_alfven_8')
    tests = dict(reset_repeat=difference(reset, original),
                 ratio_vs_previous_native=difference(ratio, previous),
                 native_vs_reset=difference(native, reset))
    output = dict(controls=sources(folder),
                  uniform=comparison(folder, 'native_homogeneous', 'homogeneous_expansion'),
                  wave=comparison(folder, 'native_alfven_8', 'alfven_8'),
                  comparisons=tests, arithmetic_only=difference(ratio, reset))
    output['passed'] = output['wave']['comparison_pass'] and all(
        row['within_limits'] for row in tests.values())
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    result = analyze(parser.parse_args().directory)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result['passed']))
