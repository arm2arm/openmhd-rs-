"""Close the two orderings of the curl change and compare the transported tracer."""

import argparse
import csv
import math
import sys
from typing import NamedTuple

from cases import receipts, require
from convergence import numbers
from frozen.cases import receipts as previous


class Moment(NamedTuple):
    mean: float
    absolute: float
    rms: float


class Sample(NamedTuple):
    time: float
    dt: float
    count: int
    values: dict
    projections: dict
    state: tuple
    checks: dict


def read(lines, expected, size):
    marker, *items = next(lines).split()
    require(marker == expected and len(items) == size, expected + ' layout')
    return items


def bounds(checks, key, values, limit=1e-10):
    require(all(math.isfinite(x) for x in values), key + ' finite')
    checks[key] = max(checks.get(key, 0), *map(abs, values))
    require(checks[key] <= limit, key + ' tolerance')


def terms(r0, r1, fields, checks):
    require(min(r0, r1) > 0, 'density')
    b00, b01, b10, b11 = fields
    u0, u1 = 1/(0.8*r0), 1/(0.8*r1)
    f0, f1 = u0*b00, u1*b11
    a = 0.5*(u0+u1)
    p0, p1 = a*(b01-b00), a*(b11-b10)
    m0, m1 = a*(b10-b00), a*(b11-b01)
    p, m = 0.5*(p0+p1), 0.5*(m0+m1)
    d = 0.5*(u1-u0)*(b00+b11)
    change = f1-f0
    bounds(checks, 'closure', [change-p0-m1-d, change-m0-p1-d, p1-p0-m1+m0, change-p-m-d])
    return dict(f0=f0, f1=f1, delta=change, P0=p0, P1=p1, M0=m0, M1=m1, P=p, M=m,
                D=d, J=p1-p0, MD=m+d)


def crossed(lines, i, volume, checks):
    index, *values = read(lines, 'CROSS', 12)
    require(index == i and volume > 0, 'label and volume')
    r0, r1, *b = numbers(values)
    q = terms(r0, r1, b[:4], checks)
    shifted = terms(r0, r1, b[4:8], checks)
    for k in ('f0', 'f1', 'delta', 'P', 'M', 'D', 'J'):
        q['gauge_' + k] = shifted[k] - q[k]
    q['gauge_update'] = b[8]/(0.8*r1) - shifted['f1']
    q['gauge_advected_delta'] = q['gauge_delta'] + q['gauge_update']
    q.update(volume=volume, density0=r0, density1=r1)
    return q


def summarize(time, dt, rows, state, checks):
    total = math.fsum(q['volume'] for q in rows)
    def mean(value):
        return math.fsum(q['volume'] * value(q) for q in rows) / total

    for q in rows:
        residual = q['delta'] - q['T']
        bounds(checks, 'closure', [residual - q['P'] - q['MD'] + q['T']])
        q['residual'] = residual
    data = {}
    for key in rows[0]:
        if key != 'volume':
            data[key] = Moment(mean(lambda q: q[key]), mean(lambda q: abs(q[key])),
                               math.sqrt(mean(lambda q: q[key]**2)))
    norm = mean(lambda q: q['residual']**2)
    projections = {}
    if norm > 0:
        for key in ('P', 'M', 'D', 'T'):
            sign = -1 if key == 'T' else 1
            projections[key] = sign*mean(lambda q: q[key]*q['residual'])/norm
        bounds(checks, 'projection', [sum(projections.values()) - 1])
    return Sample(time, dt, len(rows), data, projections, state, checks)


def analytic(case, text):
    lines = iter(text.splitlines())
    n, amplitude, dt, fit, face = numbers(read(lines, 'MAP', 5))
    require(n == int(case.split('-')[1]) and amplitude == 0.2 and dt == 0.02 and min(fit, face) >= 0,
            'prescribed map')
    checks, rows = {}, []
    bounds(checks, 'constant', numbers(read(lines, 'CONSTANT', 1)), 1e-9)
    for j in range(int(n)**3):
        i, *values = read(lines, 'EXACT', 6)
        require(int(i) == j, 'analytic cell order')
        v, x0, x1, origin, exact_sample = numbers(values)
        q = crossed(lines, i, v, checks)
        k = math.tau
        f0 = math.cos(k*x0)
        f1 = math.cos(k*origin)
        jac = 1 + k*dt*amplitude*f1
        require(jac > 0, 'positive Jacobian')
        bounds(checks, 'map', [origin + dt*amplitude*math.sin(k*origin) - x1,
                               q['density0']-1, q['density1']-1/jac], 1e-12)
        sampled = exact_sample / (0.8*q['density1'])
        q.update(T=f1-f0, initial_error=q['f0']-f0, final_error=q['f1']-f1,
                 sample_error=q['f1']-sampled, fit_error=sampled-f1)
        q['fit_change'] = q['fit_error'] - q['initial_error']
        bounds(checks, 'closure', [q['final_error']-q['sample_error']-q['fit_error'],
                                   q['delta']-q['T']-q['sample_error']-q['fit_change']])
        rows.append(q)
    require(next(lines) == 'ok', 'complete compression')
    return summarize(0., dt, rows, (fit, face), checks)


def budgets(lines, checks):
    mass, initial, opening, seeded, transported, closing, final = numbers(read(lines, 'SOURCE', 7))
    require(mass > 0, 'mass')
    bounds(checks, 'source', [(seeded-initial-opening)/mass, (transported-seeded)/mass,
                              (final-transported-closing)/mass, (final-initial-opening-closing)/mass])
    bounds(checks, 'constant', numbers(read(lines, 'CONSTANT', 1)), 1e-9)


def trajectory(case, text, prior):
    lines = iter(text.splitlines())
    old = iter(line for line in prior.splitlines() if not line.startswith(('BUDGET ', 'HEAT ')))

    def matching(marker, n):
        current = read(lines, marker, n)
        require(current == read(old, marker, n), 'previous ' + marker)
        return current

    fixture, branch, mass, e0 = matching('CASE', 4)
    require((fixture, branch) == (case, 'full') and min(numbers([mass, e0])) > 0, 'fixture')
    results = {}
    for wanted in ((0.1, 0.15) if case == 'sheet-12' else (0.32, 0.45)):
        checks = {}
        start = matching('FREEZE', 6)
        target, prev, time, step = numbers(start[:4])
        require(target == wanted and prev < wanted <= time, 'first crossed checkpoint')
        t, dt, count, offset = numbers(matching('STEP', 4))
        require(t == time and dt > 0 and count > 0 and count.is_integer() and offset > 1, 'substep')
        require(numbers(matching('OPEN', 1))[0] > 0, 'opening impulse')
        bounds(checks, 'source', numbers(read(lines, 'DRIFT', 1)))
        read(old, 'DRIFT', 1)
        cells = {}
        for _ in range(int(count)):
            i, *vals = read(lines, 'CELL', 7)
            j, *ref = read(old, 'CELL', 7)
            require(i == j and i not in cells, 'identical selected cell labels')
            volume, f0, f1, tracer, first, last = numbers(vals)
            before = numbers(ref)
            bounds(checks, 'previous', [float(vals[k])-before[k] for k in (0, 1, 2, 4, 5)], 1e-12)
            cells[i] = volume, f0, f1, tracer + 0.5*dt*last, before[3] + 0.5*dt*(first+last)
        budgets(lines, checks)
        rows = []
        for i, (volume, f0, f1, tracer, baseline) in cells.items():
            q = crossed(lines, i, volume, checks)
            bounds(checks, 'endpoints', [q['f0']-f0, q['f1']-f1], 1e-12)
            q.update(T=tracer-f0, old_residual=f1-baseline, source_effect=tracer-baseline)
            bounds(checks, 'closure', [q['delta']-q['T']-q['old_residual']+q['source_effect']])
            rows.append(q)
        streams = matching('REPLAY', 4)
        require(streams[:2] == streams[2:], 'byte-identical full replay')
        state = numbers(matching('STATE', 11))
        end, last_step, dm, momentum, energy, rho, p, fit, face, failed, linear = state
        require(last_step == step+1 and t+dt <= end+1e-12 and min(rho, p) > 0 and
                min(momentum, fit, face) >= 0 and failed == linear == 0, 'admissibility')
        require(max(abs(dm), momentum) <= 1e-10 and
                (case == 'force-192' or abs(energy) <= 1e-10), 'conservation')
        results[wanted] = summarize(time, dt, rows, state, checks)
    require(next(lines) == next(old) == 'ok', 'complete trajectory')
    return results


def load(partial=False):
    runs = receipts(partial)
    prior = previous()
    results = {}
    for case, text in runs.items():
        if case.startswith('smooth'):
            results[case, 0.] = analytic(case, text)
        else:
            pair = trajectory(case, text, prior[case+'-full'])
            results.update({(case, k): m for k, m in pair.items()})
    return results


def table(results):
    writer = csv.writer(sys.stdout)
    writer.writerow(('case', 'target', 'time', 'dt', 'count', 'quantity', 'mean', 'absolute', 'rms', 'projection'))
    for (case, target), s in results.items():
        for key, moment in s.values.items():
            writer.writerow((case, target, s.time, s.dt, s.count, key, *moment, s.projections.get(key, '')))


def show(results):
    for (case, target), s in results.items():
        print(f'{case} target {target:.2f} time {s.time:.7f} dt {s.dt:.7f} cells {s.count}')
        if len(s.state) == 2:
            print('  fit face', *(f'{x:.6g}' for x in s.state))
        else:
            print('  mass momentum energy min_rho min_p fit face', *(f'{x:.6g}' for x in s.state[2:9]))
        for keys in (('delta', 'P', 'M', 'D', 'MD', 'J', 'T', 'residual'),
                     ('P0', 'P1', 'M0', 'M1'), ('source_effect', 'old_residual'),
                     ('initial_error', 'sample_error', 'fit_error', 'fit_change', 'final_error'),
                     ('gauge_f0', 'gauge_f1', 'gauge_delta', 'gauge_P', 'gauge_M',
                      'gauge_update', 'gauge_advected_delta')):
            if keys[0] in s.values:
                print('  abs %', *(k + f'={100*s.values[k].absolute:.6f}' for k in keys))
        print('  signed mean / mean absolute / RMS residual %',
              *(f'{100*x:.6f}' for x in s.values['residual']))
        print('  projections', *(k + f'={x:.5f}' for k, x in s.projections.items()))


def checks(results):
    keys = sorted({key for s in results.values() for key in s.checks})
    print(f'{len(results)} samples, {sum(s.count for s in results.values())} cell comparisons')
    for key in keys:
        peak = max(s.checks.get(key, 0) for s in results.values())
        print(f'  max {key} {peak:.4e}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial', action='store_true')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--csv', action='store_true')
    output.add_argument('--check', action='store_true')
    args = parser.parse_args()
    data = load(args.partial)
    if args.csv:
        table(data)
    else:
        if not args.check:
            show(data)
        checks(data)
