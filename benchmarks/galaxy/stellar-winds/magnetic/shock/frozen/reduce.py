"""Verify restart and budget invariants. Compare both opening impulses cell by cell."""

import argparse
import csv
import lzma
import math
import re
import sys
from typing import NamedTuple

from cases import CASES, HERE, archive, receipts, require
from convergence import numbers

# The perpendicular jump control records and verifies these values.
R, P = 1.8753435076771594, 1.9369964088639346


class Moment(NamedTuple):
    mean: float
    absolute: float
    rms: float


class Trial(NamedTuple):
    target: float
    time: float
    dt: float
    initial: tuple
    state: tuple
    ordinary: tuple
    checks: tuple
    cells: dict


def rows(lines, marker, size):
    tag, *values = next(lines).split()
    require(tag == marker and len(values) == size, marker + ' fields')
    return values


def digests(values):
    require(all(re.fullmatch('[a-f0-9]{64}', value) for value in values), 'restart digest')
    return tuple(values)


def transport(values, dt, sheet):
    vol, f0, f1, tracer, first, last = numbers(values)
    require(vol > 0, 'cell volume')
    stretch = 0.5 * dt * (first + last)
    gap = f1 - tracer
    data = dict(volume=vol, f0=f0, f1=f1, tracer=tracer, magnetic=f1-f0,
                passive=tracer-f0, gap=gap, stretch=stretch, residual=gap-stretch)
    if not sheet:
        data.update(d_abs_f=abs(f1-1) - abs(f0-1), d_abs_tracer=abs(tracer-1) - abs(f0-1))
    return data


def heat(values, sheet):
    mass, raw, local, held, shared, paid, owed, rho, mag, p0, pl, p1 = numbers(values)
    require(min(mass, rho, p0, pl, p1) > 0 and mag >= 0, 'positive state')
    require(max(abs(raw-local-held), abs(shared-paid-owed)) <= 1e-10, 'payment')
    for change, pressure in ((local, pl), (paid, p1)):
        require(abs(pressure - p0 - (2/3)*rho*change) <= 1e-10, 'pressure response')
    data = dict(raw=raw, local=local, held=held, shared=shared, paid=paid, owed=owed,
                moved=shared-raw, reversed=float(raw*paid < 0))
    r, p, pt = (1., 1., 1.16) if sheet else (R, P, P + 0.32*R**2)
    for label, pressure in (('before', p0), ('local', pl), ('paid', p1)):
        data['K_' + label] = pressure/p * (r/rho)**(5/3) - 1
        data['p_' + label] = pressure/p - 1
        data['Pt_' + label] = (pressure+mag)/pt - 1
    for name in ('K', 'p', 'Pt'):
        for label in ('local', 'paid'):
            data['d_abs_' + name + '_' + label] = (
                abs(data[name + '_' + label]) - abs(data[name + '_before']))
    return data


def parse(case, branch, body):
    lines = iter(body.splitlines())
    fixture, mode, m0, e0 = rows(lines, 'CASE', 4)
    require((fixture, mode) == (case, branch) and min(numbers([m0, e0])) > 0, 'fixture')
    sheet = case.startswith('sheet')
    heated = not case.startswith('force')
    previous_end = 0
    runs = []
    for target in ((0.1, 0.15) if sheet else (0.32, 0.45)):
        start = rows(lines, 'FREEZE', 6)
        wanted, previous, time, step = numbers(start[:4])
        digests(start[4:])
        require(wanted == target and previous_end <= time and previous < target <= time <= target+0.05,
                'checkpoint time')
        if runs:
            prior = runs[-1]
            if time == previous_end:
                require(previous == prior.time and tuple(start[4:]) == prior.ordinary, 'adjacent checkpoint')
            else:
                require(previous >= previous_end, 'overlapping trials')
        t, dt, count, offset = numbers(rows(lines, 'STEP', 4))
        require(t == time and dt > 0 and count > 0 and count.is_integer() and offset > 1, 'substep')
        work, = numbers(rows(lines, 'OPEN', 1))
        require(work == 0 if branch == 'skip' else work > 0, 'opening impulse')
        drift, = numbers(rows(lines, 'DRIFT', 1))
        require(abs(drift) <= 1e-10, 'tracer conservation')
        cells = {}
        for _ in range(int(count)):
            i, *values = rows(lines, 'CELL', 7)
            require(i not in cells and int(i) >= 0, 'cell ID')
            cells[i] = transport(values, dt, sheet)
        budget = ()
        if heated and branch == 'full':
            budget = numbers(rows(lines, 'BUDGET', 2))
            require(max(map(abs, budget)) <= 1e-10, 'heat redistribution')
            for index in cells:
                i, *values = rows(lines, 'HEAT', 13)
                require(i == index, 'heat ID')
                cells[i].update(heat(values, sheet))
        hashes = digests(rows(lines, 'REPLAY', 4))
        require((hashes[:2] == hashes[2:]) == (branch == 'full'), 'branch restart')
        state = numbers(rows(lines, 'STATE', 11))
        end, last, mass, momentum, energy, rho, p, fit, face, failed, linear = state
        require(last == step+1 and time+dt <= end+1e-12 and end <= time+0.05+1e-12, 'outer step')
        require(min(rho, p) > 0 and min(fit, face, momentum) >= 0 and failed == linear == 0, 'admissibility')
        require(max(abs(mass), momentum) <= 1e-10 and (not heated or abs(energy) <= 1e-10), 'conservation')
        previous_end = end
        runs.append(Trial(target, time, dt, (m0, e0, *start, offset), state, hashes[:2], (drift, *budget), cells))
    require(next(lines) == 'ok', 'complete trace')
    return runs


def moments(cells):
    volumes = [c['volume'] for c in cells.values()]
    total = math.fsum(volumes)
    def moment(key):
        q = [c[key] for c in cells.values()]
        def avg(f):
            return math.fsum(v*f(x) for v, x in zip(volumes, q)) / total
        return Moment(avg(float), avg(abs), math.sqrt(avg(lambda x: x*x)))
    return {k: moment(k) for k in next(iter(cells.values())) if k != 'volume'}


def compare(full, skip):
    require((full.initial, full.dt, full.state, full.ordinary) ==
            (skip.initial, skip.dt, skip.state, skip.ordinary), 'identical restarts and steps')
    require(full.cells.keys() == skip.cells.keys(), 'paired cohort')
    paired = {}
    for i, a in full.cells.items():
        b = skip.cells[i]
        require(a['volume'] == b['volume'] and a['f0'] == b['f0'], 'paired cells')
        delta = {key: a[key]-b[key] for key in ('f1', 'tracer', 'gap', 'stretch', 'residual')}
        paired[i] = dict(volume=a['volume'], **delta)
    return moments(paired)


def previous(case, trial, full):
    """Additional comparison with the previous independent substep histories."""
    mode, n = case.split('-')
    fixture = dict(sheet='sheet', long='long').get(mode, 'box')
    name = f'{fixture}-{"force" if mode == "force" else "heat"}-{n}.txt.xz'
    body = lzma.decompress((HERE.parent / 'stages' / 'rows' / name).read_bytes()).decode()
    lines = body.splitlines()
    index, = [i for i, line in enumerate(lines) if line.startswith('STEP ') and
              float(line.split()[1]) == trial.time]
    dt, count, vol, _, _ = numbers(lines[index].split()[2:])
    require(dt == trial.dt and count == len(trial.cells) and
            abs(vol - math.fsum(c['volume'] for c in trial.cells.values())) < 1e-12, 'archived cohort')
    errors = []
    offset = 0 if fixture == 'sheet' else 1
    for stage, name in ((1, 'f0'), (3, 'f1')):
        values = numbers(lines[index+stage].split()[1:])
        errors.append(abs(full[name].mean - offset - values[8]))
        mae = math.fsum(c['volume'] * abs(c[name]-offset) for c in trial.cells.values()) / vol
        errors.append(abs(mae - values[9]))
    if 'paid' in full:
        for stage, suffix in ((4, 'before'), (5, 'paid')):
            values = numbers(lines[index+stage].split()[1:])
            for k, field in enumerate(('Pt', 'K', 'p'), start=1):
                moment = full[field + '_' + suffix]
                errors.extend((abs(moment.mean-values[8+4*k]), abs(moment.absolute-values[9+4*k])))
    return errors


def load(partial=False):
    runs = receipts(partial)
    jump = archive('jump').read_text().split(' ... JUMP ')[1].splitlines()[0]
    r, p, _ = numbers(jump.split())
    require((r, p) == (R, P), 'shock reference')
    results = {}
    for case in CASES:
        if partial and any(case + '-' + b not in runs for b in ('full', 'skip')):
            continue
        full, skip = [parse(case, b, runs[case + '-' + b]) for b in ('full', 'skip')]
        for a, b in zip(full, skip):
            paired = compare(a, b)
            data = dict(full=moments(a.cells), skip=moments(b.cells), paired=paired)
            checks = previous(case, a, data['full'])
            results[case, a.target] = a, b, data, checks
    return results


def table(results):
    out = csv.writer(sys.stdout)
    out.writerow(('case', 'target', 'time', 'dt', 'count', 'branch', 'quantity', 'mean', 'absolute', 'rms'))
    for (case, target), (a, _, data, _) in results.items():
        for branch, values in data.items():
            for name, moment in values.items():
                out.writerow((case, target, a.time, a.dt, len(a.cells), branch, name, *moment))


def show(results):
    for (case, target), (a, b, data, _) in results.items():
        full, skip = data['full'], data['skip']
        print(f'{case} {target:.2f} time {a.time:.7f} dt {a.dt:.7f} cells {len(a.cells)}')
        print('  mass momentum energy min_rho min_p fit face', *(f'{x:.4e}' for x in a.state[2:9]))
        print('  full and skip budget residuals', *(f'{x:.3e}' for x in (*a.checks, *b.checks)))
        print('  transport in parts per thousand, signed mean / mean absolute / RMS')
        for branch, values in data.items():
            names = ('magnetic', 'passive', 'gap', 'stretch', 'residual') if branch != 'paired' else values
            print(' ', branch, *(k + '=' + '/'.join(f'{1e3*x:.5f}' for x in values[k]) for k in names))
        if 'd_abs_f' in full:
            print('  change in MAE (points), magnetic/tracer/skip magnetic',
                  *(f'{100*x.mean:+.7f}' for x in (full['d_abs_f'], full['d_abs_tracer'], skip['d_abs_f'])))
        if 'paid' in full:
            print('  specific heat signed / absolute', *(k + '=' + '/'.join(f'{x:.6g}' for x in full[k][:2])
                  for k in ('raw', 'local', 'paid', 'moved', 'owed', 'held')))
            print(f'  opposite sign by volume {100*full["reversed"].mean:.3f}%')
            for quantity in ('K', 'p', 'Pt'):
                q = [full[quantity + '_' + key] for key in ('before', 'local', 'paid')]
                print(' ', quantity, 'initial absolute variation %, local and paid changes in points',
                      f'{100*q[0].absolute:.6f}', *(f'{100*(x.absolute-q[0].absolute):+.6f}' for x in q[1:]))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--csv', action='store_true')
    mode.add_argument('--check', action='store_true')
    args = parser.parse_args()
    results = load(args.partial)
    if args.csv:
        table(results)
    else:
        if not args.check:
            show(results)
        matched = [x for _, _, _, errors in results.values() for x in errors]
        print(f'{len(results)} matched checkpoints, {len(matched)} archived moments, '
              f'maximum difference {max(matched, default=0):.3g}')
        if args.check:
            require(results and max(matched) <= 1e-12, 'previous stage measurements')
