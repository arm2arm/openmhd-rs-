#!/usr/bin/env python3
"""Replay the eight short grid histories and their two archived stage baselines.

Run python3 -B grid.py DIRECTORY. A failed new stress or cooling window
returns status 1 after the full report. Neither outcome releases longer runs.
"""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from check import HERE, close, pilot, require
from failure import ledger, receipts, trapezoid
from stages import EDGE, STAGE, balance, window


SIZES = (32, 64)
RATES = (128, 256)
SAMPLES = 16
END = 4


def physical_window(rows, edges, stages, gamma, dt):
    """Keep the original cell-stress measurement separate from discrete closure."""
    result = window(rows, edges, stages, gamma, dt)
    account = ledger(rows, gamma)
    cooling = result['cooling']
    law = trapezoid([row['pressure'] for row in rows]) / ((gamma - 1) * 20)
    error = law / cooling - 1
    terms = result['signed_terms']
    face = math.fsum(terms[k] for k in ('advection', 'pressure', 'riemann', 'blend'))
    result.update(q=trapezoid([row['q'] for row in rows]),
                  alpha=trapezoid([row['alpha'] for row in rows]),
                  storage=account['storage'], shear_power=account['shear_power'],
                  cooling_law=law, cooling_error=error, cooling_passed=abs(error) < 0.001,
                  stress_passed=abs(result['original_residual']) < 0.1 * cooling,
                  blend_over_cooling=terms['blend'] / cooling, face_over_cooling=face / cooling)
    return result


def read_stage(line, step, index, offset, dt):
    s = pilot.parse(line, 'STAGE', STAGE)
    require((s['step'], s['stage'], s['time']) == (step, index, (step - 1 + offset) * dt),
            'stage order or clock')
    close(s['lab'], s['seam'] + s['orbit'] + s['gravity_work'], 'laboratory power')
    close(s['peculiar'], s['face'] + s['viscous'] + s['gravity_work'] - s['background'],
          'peculiar power')
    close(s['viscous'], s['viscous_cell'], 'viscous power')
    return s


def replay(directory, meta, name, n, rate, *, contact=False):
    baseline = rate == 64
    gamma, dt, stride = pilot.PILOTS[name], 1 / rate, rate // SAMPLES
    key = name if baseline else f'{name}-{n}-{rate}'
    args = ['--stage-work', name] if baseline else ['--grid-work', name, str(n), str(rate)]
    header = f'STAGE_WORK_V1 {name} 32 256' if baseline else f'GRID_WORK_V1 {name} {n} {rate}'
    if contact:
        require(rate == 128 and n in SIZES, 'unexpected contact grid')
        args[0] = '--contact-work'
        header = f'CONTACT_WORK_V1 {name} {n} {rate}'
    binary = meta['binaries']['sheet-stress']
    job = meta['runs'][key]
    raw = (directory / f'{key}.txt').read_bytes()
    digest = sha256(raw).hexdigest()
    require(re.fullmatch('[0-9a-f]{64}', binary) and job['return_code'] == 0
            and job['args'] == ['timeout', '900', './solver', *args]
            and job['inputs']['solver'] == binary and job['archived_sha256'] == digest,
            f'{key}: receipt or input')
    lines = iter(raw.decode('ascii').splitlines())

    def take():
        line = next(lines, None)
        require(line is not None, f'{key}: truncated history')
        return line

    require(take() == f'{header} {binary}' and take().split() == ['COLUMNS', *pilot.COLUMNS]
            and take().split() == ['STAGE_COLUMNS', *STAGE]
            and take().split() == ['EDGE_COLUMNS', *EDGE], f'{key}: headers')
    rows, edges, stages, errors, states = [], [], [], [], {}
    for step in range(END * rate + 1):
        if step:
            for index, offset in enumerate((0, 1, 0.5)):
                stages.append(read_stage(take(), step, index, offset, dt))
        if step % stride == 0:
            row = pilot.parse(take(), 'ROW', pilot.COLUMNS)
            require(row['steps'] == step and row['t'] == step * dt, f'{key}: sample clock')
            # The pilot expects four steps per sample. Only its temporary
            # copy uses that convention, after checking the actual step.
            index = step // stride
            pilot.check_row(dict(row, steps=4 * index), index, gamma)
            if not step:
                pilot.initial(row, gamma)
            rows.append(row)
        edge = pilot.parse(take(), 'EDGE', EDGE)
        require(edge['step'] == step and edge['time'] == step * dt, f'{key}: edge clock')
        if step % stride == 0:
            energy = row['pressure'] / (gamma - 1) + row['kinetic'] + row['magnetic'] + row['potential']
            close(edge['energy'], energy, 'boundary energy')
            for field in ('gravity_balance', 'cooled'):
                close(edge[field], row[field], 'boundary ' + field)
        if step:
            require(edge['cooled'] > edges[-1]['cooled'], 'non-increasing cooling')
            _, error = balance(stages[-3:], edges[-1], edge, dt)
            errors.append(abs(error))
        else:
            for field in EDGE[3:-1]:
                close(edge[field], 0, 'initial ' + field)
        edges.append(edge)
        if step in (2 * rate, END * rate):
            epoch = step // rate
            match = re.fullmatch(rf'STATE {epoch} ([0-9a-f]{{64}})', take())
            require(match, f'{key}: invalid checkpoint')
            # Fingerprints include the executable. Retain them only for provenance.
            states[str(epoch)] = match[1]
    require(take() == 'END 4' and next(lines, None) is None, f'{key}: trailer')

    windows = [physical_window(rows[j*SAMPLES:(j+1)*SAMPLES+1], edges[j*rate:(j+1)*rate+1],
                               stages[3*j*rate:3*(j+1)*rate], gamma, dt) for j in range(END)]
    if baseline:
        original = (HERE / 'rows' / f'{name}-5.txt').read_text().splitlines()
        reference = [pilot.parse(s, 'ROW', pilot.COLUMNS) for s in original if s.startswith('ROW ')]
        require(len(reference) >= len(rows), f'{key}: incomplete original samples')
        for row, target in zip(rows, reference):
            for field in pilot.COLUMNS:
                close(row[field], target[field], f'{name}: baseline {row["steps"]} {field}')
        failed = [w['start'] for w in windows if not w['stress_passed']]
        require(failed == ([3] if name == 'g2' else []) and all(w['cooling_passed'] for w in windows),
                f'{name}: archived window decisions changed')
    return dict(n=n, steps_per_unit=rate, sha256=digest, states=states, samples=len(rows),
                stages=len(stages), max_step_error=max(errors), windows=windows,
                stress_passed=all(w['stress_passed'] for w in windows),
                cooling_passed=all(w['cooling_passed'] for w in windows))


def differences(coarse, fine):
    """Fine minus coarse, at common epochs. No inferred order or convergence gate."""
    fields = ('q', 'alpha', 'original_residual', 'original_ratio', 'blend_over_cooling',
              'face_over_cooling', 'cooling_error')
    changes = []
    for a, b in zip(coarse['windows'], fine['windows']):
        delta = {key: b[key] - a[key] for key in fields}
        terms = {key: b['signed_terms'][key] - value for key, value in a['signed_terms'].items()}
        changes.append(dict(start=a['start'], end=a['end'], signed_terms=terms, **delta))
    return changes


def audit(directory):
    receipts()
    archive = HERE / 'stages'
    old_meta = json.loads((archive / 'provenance.json').read_text())
    baselines = {name: replay(archive, old_meta, name, 32, 64) for name in pilot.PILOTS}
    meta = json.loads((directory / 'provenance.json').read_text())
    cases = {f'{name}-{n}-{rate}': replay(directory, meta, name, n, rate)
             for name in pilot.PILOTS for n in SIZES for rate in RATES}
    comparisons = dict(from_baseline={}, fixed_grid={}, fixed_rate={})
    for name, old in baselines.items():
        for n in SIZES:
            for rate in RATES:
                key = f'{name}-{n}-{rate}'
                comparisons['from_baseline'][key] = differences(old, cases[key])
            comparisons['fixed_grid'][f'{name}-{n}'] = differences(
                cases[f'{name}-{n}-128'], cases[f'{name}-{n}-256'])
        for rate in RATES:
            comparisons['fixed_rate'][f'{name}-{rate}'] = differences(
                cases[f'{name}-32-{rate}'], cases[f'{name}-64-{rate}'])
    stress = all(case['stress_passed'] for case in cases.values())
    cooling = all(case['cooling_passed'] for case in cases.values())
    failed = [dict(case=key, start=w['start'], end=w['end'], stress_passed=w['stress_passed'],
                   cooling_passed=w['cooling_passed'])
              for key, case in cases.items() for w in case['windows']
              if not (w['stress_passed'] and w['cooling_passed'])]
    return dict(passed=stress and cooling, stress_passed=stress, cooling_passed=cooling,
                failed_windows=failed, later_stages_released=False,
                executable_sha256=meta['binaries']['sheet-stress'],
                baselines=baselines, cases=cases, comparisons=comparisons)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    report = audit(parser.parse_args().directory)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(int(not report['passed']))
