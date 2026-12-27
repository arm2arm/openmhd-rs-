#!/usr/bin/env python3
"""Check staged contact-flux transients, preserving any rejected window."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

from check import HERE, N, close, endpoint, measure, pilot, prerequisites, require
from contact import compare
from failure import ledger


def reduce_case(folder, meta, name, gamma, end=5):
    key = f'{name}-{end}'
    raw = (folder / (key + '.txt')).read_bytes()
    job = meta['runs'][key]
    binary = meta['binaries']['sheet-stress']
    require(job['args'] == ['timeout', '900', './solver', '--contact-balance', name, str(end)]
            and job['inputs']['solver'] == binary and job['return_code'] in (0, 1)
            and sha256(raw).hexdigest() == job['archived_sha256']
            and sha256(raw + b'\n'*job['trailing_lfs_removed']).hexdigest() == job['output_sha256'],
            f'{key}: receipt')
    lines = iter(raw.decode('ascii').splitlines())

    def take():
        line = next(lines, None)
        require(line is not None, f'{key}: truncated output')
        return line

    previous = (HERE / 'contact' / f'{name}-32-128.txt').read_text().splitlines()
    prefix = [pilot.parse(s, 'ROW', pilot.COLUMNS) for s in previous if s.startswith('ROW ')]
    require(len(prefix) == 65 and take() == f'CONTACT_BALANCE_V1 {name} {N} {end} {binary}'
            and take().split() == ['COLUMNS', *pilot.COLUMNS]
            and take().split() == ['MEANS', *pilot.MEANS], f'{key}: header')
    rows, windows = [], []
    for i in range(16*end+1):
        row = pilot.parse(take(), 'ROW', pilot.COLUMNS)
        require(row['steps'] == 8*i, f'{key}: wrong clock')
        pilot.check_row(dict(row, steps=4*i), i, gamma)
        if i < len(prefix):
            for field in pilot.COLUMNS:
                close(row[field], prefix[i][field], f'{key}: step {i*8} {field}')
        if i:
            require(row['cooled'] > rows[-1]['cooled'], 'cooling did not increase')
        else:
            pilot.initial(row, gamma)
        rows.append(row)
        starts = [i-16] if i and i % 16 == 0 else []
        starts += {32: [0], 40: [0], 80: [40, 0], 160: [80, 0], 320: [160, 0]}.get(i, [])
        for start in starts:
            block = rows[start:]
            line = take()
            try:
                windows.append(measure(block, gamma, line))
            except ValueError as exc:
                # The shared reader checks every printed quantity before this guard.
                if str(exc) != 'failed window energy check':
                    raise
                require(job['return_code'] == 1 and take() == 'Error: "failed finite-window energy account"'
                        and next(lines, None) is None, f'{key}: stop status')
                failed = pilot.parse(line, 'WINDOW', pilot.MEANS)
                failed.update(ledger(block, gamma))
                failed['residual_over_cooling'] = failed['residual']/failed['cooling']
                return dict(passed=False, samples=len(rows), windows=windows, rejected=failed)
        if i in (32, 80, 160, 320):
            require(re.fullmatch(rf'STATE {i//16} [0-9a-f]{{64}}', take()), 'checkpoint marker')
    require(job['return_code'] == 0 and take() == f'CELLS {N**2}', 'missing endpoint')
    cells = [pilot.parse(take(), 'CELL', ('m', 'px', 'py', 'pz', 'e')) for _ in range(N*N)]
    require(take() == f'END {end}' and next(lines, None) is None, 'invalid trailer')
    error = endpoint(cells, gamma, rows[-1])
    first = next(w for w in windows if (w['start'], w['end']) == (0, end/2))
    second, whole = windows[-2:]
    require((first['start'], first['end'], second['start'], second['end']) == (0, end/2, end/2, end),
            'wrong half windows')
    drift = {k: (second[k]-first[k])/whole[k] for k in ('pressure', 'q')}
    drift['weighted_over_prediction'] = (second['weighted_over_prediction']
                                         - first['weighted_over_prediction'])
    drift['stress'] = {k: second[k]-first[k] for k in pilot.STRESSES}
    return dict(passed=True, samples=len(rows), windows=windows, endpoint_max_abs_error=error,
                half_drift=drift)


def review(folder):
    prerequisites()
    previous = compare(HERE / 'control', HERE / 'contact')
    require(previous['passed'] and previous == json.loads((HERE / 'contact/summary.json').read_bytes()),
            'short run changed')
    meta = json.loads((folder / 'provenance.json').read_bytes())
    cases = {k: reduce_case(folder, meta, k, v) for k, v in pilot.PILOTS.items()}
    return dict(passed=all(r['passed'] for r in cases.values()),
                binary=meta['binaries']['sheet-stress'], later_stages_released=False, cases=cases)


def ladder(folder, through):
    """Retry the quarter-time pair and require exact histories on every extension."""
    original = HERE / 'duration'
    quarter = review(original)
    require(quarter['passed'] and quarter == json.loads((original/'summary.json').read_text()),
            'original contact pair')
    meta = json.loads((folder / 'provenance.json').read_bytes())
    reports, prefix = {}, {}
    for end in (5, 10, 20):
        passed = True
        for name, gamma in pilot.PILOTS.items():
            key = f'{name}-{end}'
            case = reduce_case(folder, meta, name, gamma, end)
            lines = (folder / f'{key}.txt').read_bytes().splitlines()[1:]
            if end == 5:
                old = (original / f'{key}.txt').read_bytes().splitlines()[1:]
                require([l for l in old if not l.startswith(b'STATE ')] ==
                        [l for l in lines if not l.startswith(b'STATE ')], f'{key}: repeat')
            else:
                require(lines[:len(prefix[name])] == prefix[name], f'{key}: prefix changed')
            if case['passed']:
                prefix[name] = lines[:lines.index(f'CELLS {N*N}'.encode())]
            passed = passed and case['passed']
            reports[key] = case
        if end == through:
            return dict(passed=passed, through=end, cases=reports,
                        binary=meta['binaries']['sheet-stress'])
        require(passed, f'cannot proceed beyond {end}')
    raise ValueError('unknown endpoint')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--through', type=int, choices=(5, 10, 20))
    args = parser.parse_args()
    result = review(args.folder) if args.through is None else ladder(args.folder, args.through)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result['passed']))
