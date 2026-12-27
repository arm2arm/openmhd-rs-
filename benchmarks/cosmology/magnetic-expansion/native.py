#!/usr/bin/env python3
"""Check the in-place source, continued trajectories and archived split comparison."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from check import CASES, check, records, relative_difference, require


def verified(directory, name, target=None):
    entry = json.loads((directory / 'provenance.json').read_text())
    row = entry['runs'][name]
    path = directory / (name + '.txt')
    saved = path.read_bytes()
    require(row['return_code'] == 0 and sha256(saved).hexdigest() == row['archived_sha256']
            and row['args'] == ['./solver', name, '--exact', '--nocapture'],
            f'{name}: changed receipt or output')
    if target:
        require(entry['binaries'][target] == row['inputs']['solver'], f'{name}: binary mismatch')
    return path


def sources(directory):
    data = {}
    for case, marker in [('rejects_incompatible_sources_atomically', ''),
                         ('nonuniform_field_scalar_and_work', 'SOURCE'),
                         ('native_restart_preserves_expansion', 'RESTART')]:
        path = verified(directory, case, 'fixed_expansion')
        rows = list(records(path, case, ('SOURCE ', 'RESTART ')))
        require([tag for tag, _ in rows] == ([marker] if marker else []), f'{case}: records')
        if marker:
            data[marker] = rows[0][1]
    work, expected, inverse, pressure, field = data['SOURCE']
    time, second, residual = data['RESTART']
    require(work > 0 and abs(work - expected) < 1e-12 and abs(work + inverse) < 1e-12
            and 0 <= pressure < 1e-10 and 0 <= field < 1e-12, 'source or reversal')
    require(time == 2 / 1024 and second > 0 and abs(residual) < 1e-12, 'restart or budget')
    return data


def comparison(directory, case, original):
    previous = Path(__file__).resolve().parent / 'followup'
    path = verified(directory, case, 'magnetic_expansion')
    old = verified(previous, original)
    report, wave = check(directory, case, spec=CASES[original])
    _, baseline = check(previous, original)
    before = [v for _, v in records(old, original, ('EXPAND ',))]
    now = [v for _, v in records(path, case, ('EXPAND ',))]
    resumed = [v for _, v in records(path, case, ('CONTINUE ',))]
    require(len(now) == len(before) == 16 and len(resumed) == 8, f'{case}: length')
    for j, (step, tau, scale, work) in enumerate(resumed, 9):
        require((j, tau, scale, work) == (step, now[j-1][3], now[j-1][2], now[j-1][10]),
                f'{case}: inconsistent continuation at {j}')
    delta = max(abs(x - y) for a, b in zip(before, now) for x, y in zip(a, b))
    require(delta < 1e-10, f'{case}: budget or trajectory mismatch')
    report.update(resumed_steps=len(resumed), max_row_change=delta)
    if wave:
        changes = list(map(relative_difference, wave[0], baseline[0], baseline[1]))
        report['comparison_pass'] = report['wave_pass'] and max(changes) < 1e-8
        report['relative_changes'] = changes
    else:
        trans = [v for _, v in records(path, case, ('TRANSVERSE ',))]
        require([j for j, _ in trans] == list(range(1, 17))
                and all(0 <= v < 1e-10 for _, v in trans), 'transverse field')
        report['max_transverse'] = max(v for _, v in trans)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    folder = parser.parse_args().directory
    output = dict(controls=sources(folder),
                  uniform=comparison(folder, 'native_homogeneous', 'homogeneous_expansion'),
                  wave=comparison(folder, 'native_alfven_8', 'alfven_8'))
    output['passed'] = output['wave']['comparison_pass']
    print(json.dumps(output, indent=2, allow_nan=False))
    raise SystemExit(int(not output['passed']))
