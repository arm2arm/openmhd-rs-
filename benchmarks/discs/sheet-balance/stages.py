#!/usr/bin/env python3
"""Replay measured stage work and attribute the original finite-window residual."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from check import HERE, S, close, pilot, require
from failure import ledger, receipts, trapezoid


STAGE = ('step stage time reynolds trace_adv trace_pressure riemann face face_seam '
         'viscous viscous_cell gravity seam orbit gravity_work background lab peculiar').split()
EDGE = ('step time energy cooled gravity_balance shear_work seam orbit gravity_work '
        'background lab').split()
DT = 1 / 64


def integrate(stages, dt=DT):
    require(len(stages) > 0 and len(stages) % 3 == 0, 'incomplete stage set')
    return {key: dt * math.fsum(row[key] * (1, 1, 4)[i % 3]
                                for i, row in enumerate(stages)) / 6 for key in STAGE[3:]}


def balance(segment, start, end, dt=DT):
    total = integrate(segment, dt)
    change = {k: end[k] - start[k] for k in EDGE}
    for key in ('seam', 'orbit', 'gravity_work', 'background', 'shear_work', 'lab'):
        measured = change[key] + (change['cooled'] if key == 'lab' else 0)
        close(measured, total['gravity' if key == 'shear_work' else key], key)
    physical = total['face'] + total['viscous'] + total['gravity']
    error = change['energy'] + change['cooled'] - change['gravity_balance'] - physical
    close(error, 0, 'discrete energy')
    return total, error


def window(rows, edges, stages, gamma, dt=DT):
    require(len(rows) == 17 and rows[-1]['t'] - rows[0]['t'] == 1, 'window')
    total, closure = balance(stages, edges[0], edges[-1], dt)
    old = ledger(rows, gamma)
    require(old['cooling'] > 0, 'nonpositive cooling')
    residual = old['storage'] + old['cooling'] - old['shear_power']
    terms = dict(advection=total['trace_adv'] - total['reynolds'],
                 pressure=total['trace_pressure'],
                 riemann=total['riemann'] - total['trace_adv'] - total['trace_pressure'],
                 blend=total['face'] - total['riemann'])
    for key in ('reynolds', 'viscous', 'gravity'):
        sampled = S * trapezoid([row[key] for row in rows])
        terms[key + '_sampling'] = total[key] - sampled
    terms['gravity_balance'] = old['gravity_balance_rate']
    close(math.fsum(terms.values()), residual, 'residual decomposition')
    return dict(start=rows[0]['t'], end=rows[-1]['t'], cooling=old['cooling'],
                original_residual=residual, original_ratio=residual / old['cooling'],
                face_seam=total['face_seam'], integrated=total, signed_terms=terms,
                discrete_error=closure)


def replay(directory, name, gamma, meta):
    path = directory / (name + '.txt')
    job = meta['runs'][name]
    binary = meta['binaries']['sheet-stress']
    require(job['return_code'] == 0 and job['inputs']['solver'] == binary
            and job['args'] == ['timeout', '900', './solver', '--stage-work', name]
            and sha256(path.read_bytes()).hexdigest() == job['archived_sha256'],
            f'{name}: receipt or input')
    old = (HERE / 'rows' / (name + '-5.txt')).read_text().splitlines()
    reference = [pilot.parse(line, 'ROW', pilot.COLUMNS) for line in old if line.startswith('ROW ')]
    lines = iter(path.read_text().splitlines())
    require(next(lines) == f'STAGE_WORK_V1 {name} 32 256 {binary}'
            and next(lines).split() == ['COLUMNS', *pilot.COLUMNS]
            and next(lines).split() == ['STAGE_COLUMNS', *STAGE]
            and next(lines).split() == ['EDGE_COLUMNS', *EDGE], f'{name}: headers')
    stages, edges, rows, errors = [], [], [], []
    for step in range(257):
        if step:
            for index, offset in enumerate((0, 1, 0.5)):
                s = pilot.parse(next(lines), 'STAGE', STAGE)
                require((s['step'], s['stage'], s['time']) ==
                        (step, index, DT * (step - 1 + offset)), 'stage order or clock')
                close(s['lab'], s['seam'] + s['orbit'] + s['gravity_work'], 'laboratory power')
                close(s['peculiar'], s['face'] + s['viscous'] + s['gravity_work'] - s['background'],
                      'peculiar power')
                close(s['viscous'], s['viscous_cell'], 'viscous power')
                stages.append(s)
        if step % 4 == 0:
            row = pilot.parse(next(lines), 'ROW', pilot.COLUMNS)
            pilot.check_row(row, step // 4, gamma)
            for key, target in reference[step // 4].items():
                close(row[key], target, f'archived {step} {key}')
            rows.append(row)
        edge = pilot.parse(next(lines), 'EDGE', EDGE)
        require(edge['step'] == step and edge['time'] == step * DT, 'edge clock or order')
        if step % 4 == 0:
            energy = row['pressure'] / (gamma - 1) + row['kinetic'] + row['magnetic'] + row['potential']
            close(edge['energy'], energy, 'boundary energy')
            for key in ('gravity_balance', 'cooled'):
                close(edge[key], row[key], 'boundary ' + key)
        if step:
            require(edge['cooled'] > edges[-1]['cooled'], 'non-increasing cooling')
            _, error = balance(stages[-3:], edges[-1], edge)
            errors.append(abs(error))
        else:
            for key in EDGE[3:-1]:
                close(edge[key], 0, f'initial {key}')
        edges.append(edge)
        if step in (128, 256):
            line = next(lines)
            require(re.fullmatch(f'STATE {step // 64} [0-9a-f]{{64}}', line), 'checkpoint syntax')
            if step == 128:
                # The native image embeds the executable fingerprint. Retain the
                # failed cross-build condition while reducing all powers.
                same_checkpoint = line in old
    require(list(lines) == ['END 4'], 'missing or trailing data')
    windows = [window(rows[j*16:j*16+17], edges[j*64:j*64+65], stages[j*192:j*192+192], gamma)
               for j in range(4)]
    require((abs(windows[-1]['original_ratio']) >= 0.1) == (name == 'g2'),
            'changed original [3,4] decision')
    return dict(max_step_error=max(errors), stages=len(stages), windows=windows,
                original_checkpoint_match=same_checkpoint,
                identical_printed_samples=rows == reference[:len(rows)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    folder = parser.parse_args().directory
    receipts()
    record = json.loads((folder / 'provenance.json').read_text())
    output = {name: replay(folder, name, gamma, record) for name, gamma in pilot.PILOTS.items()}
    output['passed'] = all(row['original_checkpoint_match'] for row in output.values())
    print(json.dumps(output, indent=2, allow_nan=False))
    raise SystemExit(int(not output['passed']))
