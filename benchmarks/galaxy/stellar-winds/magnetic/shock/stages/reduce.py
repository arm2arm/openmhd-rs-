"""Validate the paired traces and decompose changes of the central error."""

import argparse
import csv
import math
import sys
from typing import NamedTuple

from cases import CASES, receipts, require
from convergence import numbers, profiles as previous, window

STAGES = ('INPUT', 'FIRST', 'TRANSPORT', 'SECOND', 'HEAT')
FIELDS = ('flux_per_mass', 'total_pressure', 'entropy', 'gas_pressure', 'Bz')
BINS = ('early', 'middle', 'late')


class Moment(NamedTuple):
    mean: float
    absolute: float
    rms: float
    cell_change: float


class Sample(NamedTuple):
    work: float
    kick: float
    specific: tuple
    fields: tuple


class Step(NamedTuple):
    time: float
    dt: float
    count: int
    volume: float
    rho_min: float
    pressure_min: float
    stages: tuple


class Run(NamedTuple):
    seed: str
    steps: tuple
    state: tuple
    endpoint: tuple


def stage(line, name, mode, before):
    tag, *fields = line.split()
    require(tag == name and len(fields) == 28, 'stage layout')
    values = numbers(fields)
    moments = tuple(Moment(*values[j:j+4]) for j in range(8, 28, 4))
    sample = Sample(*values[:2], values[2:8], moments)
    for m in moments:
        require(abs(m.mean) <= m.absolute + 1e-12 and m.absolute <= m.rms + 1e-12
                and m.cell_change >= 0, 'moments')
    for avg, absolute in zip(sample.specific[::2], sample.specific[1::2]):
        require(abs(avg) <= absolute + 1e-12, 'specific energy moments')
    if before:
        require(abs(sample.work - before.work - sample.kick) <= 1e-10, 'magnetic work ledger')
        for q, old in zip(moments, before.fields):
            require(abs(q.absolute - old.absolute) <= q.cell_change + 1e-12, 'paired increment')
    if name not in ('FIRST', 'SECOND'):
        require(sample.kick == 0 and not any(sample.specific[:2]), 'work outside a kick')
    if name != 'HEAT' or mode == 'force':
        require(not any(sample.specific[2:]), 'heat where disabled')
    if name == 'HEAT':
        require(moments[0].cell_change == 0, 'changed flux at settlement')
        if mode == 'force':
            require(not any(m.cell_change for m in moments), 'force-only settlement')
    return sample


def parse(case, mode, n, body):
    lines = iter(body.splitlines())
    kind, fixture, model, size, seed, *initial = next(lines).split()
    require((kind, fixture, model, int(size)) == ('SEED', case, mode, n), 'case identity')
    require(len(seed) == 64 and len(initial) == 2 and min(numbers(initial)) > 0, 'initial state')
    end = 0.2 if case == 'sheet' else 0.6
    bins = ([], [], [])
    last = None
    for line in lines:
        if line.startswith('STATE '):
            break
        tag, *parts = line.split()
        require(tag == 'STEP' and len(parts) == 6, 'step layout')
        t, dt, count, vol, rho, p = numbers(parts)
        require(end / 4 <= t < end and min(dt, vol, rho, p, count) > 0, 'time or positivity')
        stages = []
        for name in STAGES:
            stages.append(stage(next(lines), name, mode, stages[-1] if stages else None))
        step = Step(t, dt, int(count), vol, rho, p, tuple(stages))
        if last:
            require(abs(last.time + last.dt - t) < 1e-12, 'missing or repeated substep')
            require(abs(last.stages[-1].work - stages[0].work) <= 1e-10, 'between-step work')
        else:
            require(t <= end / 4 + 0.05, 'late start')
        bins[int(t >= end/2) + int(t >= 3*end/4)].append(step)
        last = step
    require(all(bins) and abs(last.time + last.dt - end) < 1e-12, 'missing interval')
    state = numbers(line.split()[1:])
    time, _, _, mass, momentum, energy, rho, p, fit, face, missed, linear = state
    require(time == end and min(rho, p) > 0 and min(fit, face) >= 0 and missed == linear == 0,
            'endpoint admissibility')
    require(abs(mass) <= 1e-10 and 0 <= momentum <= 1e-10 and (mode == 'force' or abs(energy) <= 1e-10),
            'endpoint conservation')
    if case == 'sheet':
        key, value = next(lines).split()
        endpoint = numbers([value])
        require(key == 'ENTROPY' and endpoint[0] >= 0, 'sheet endpoint')
    else:
        endpoint = window(next(lines), 'primary').bias
        for zone in ('core', 'shoulder', 'outer'):
            window(next(lines), zone)
    key, work = next(lines).split()
    require(key == 'WORK' and abs(float(work) - last.stages[-1].work) <= 1e-10 and next(lines) == 'ok',
            'final magnetic work')
    return Run(seed, bins, state, endpoint)


def load(partial=False):
    runs = {}
    for label, body in receipts(partial).items():
        case, mode, size = label.split('-')
        key = case, mode, int(size)
        try:
            runs[key] = parse(*key, body)
        except (ValueError, StopIteration) as exc:
            raise ValueError(f'{label} failed {exc}') from exc
    for case, sizes in CASES.items():
        for n in sizes:
            pair = [r for (c, _, k), r in runs.items() if (c, k) == (case, n)]
            require(len({r.seed for r in pair}) <= 1, f'{case}-{n} seed mismatch')
    return runs


def agreement(runs):
    old = previous()
    errors = []
    for (case, mode, n), run in runs.items():
        if case == 'sheet' or (case == 'long' and mode == 'force'):
            continue
        ref = old['long' if case == 'long' else mode, n][-1].windows['primary'].bias
        for q, x, y in zip(('rho', 'p', 'Bz'), run.endpoint, ref):
            errors.append(abs(x-y))
            if abs(x-y) > 0.00005:
                print(f'FAIL {case}-{mode}-{n} {q} shift {x-y:+.9e}')
    largest = max(errors, default=math.inf)
    print(f'{len(errors)}/18 previous shock means compared, maximum absolute difference {largest:.3e}')
    return len(errors) == 18 and largest <= 0.00005


def change(steps, field):
    """Sum paired increments. Only the interval boundaries use different cohorts."""
    values = [[s.fields[field].absolute for s in step.stages] for step in steps]
    delta = [sum(v[j]-v[j-1] for v in values) for j in range(1, 5)]
    between = sum(b[0]-a[-1] for a, b in zip(values, values[1:]))
    start, finish = values[0][0], values[-1][-1]
    require(abs(finish-start-sum(delta)-between) <= 1e-10, 'interval closure')
    return (start, *delta, between, finish)


def activity(steps, field):
    return tuple(sum(step.stages[j].fields[field].cell_change for step in steps) for j in range(1, 5))


def energy(steps):
    return tuple(sum(s.specific[j] for step in steps for s in step.stages) for j in range(6))


def table(runs):
    print('case, N, interval, variable, start, kick1, transport, kick2, heat, between, finish (%)')
    for (case, mode, n), run in runs.items():
        kind = 'sheet entropy' if case == 'sheet' else 'inner 60% biases (rho, p, Bz)'
        print(f'{case}-{mode} {n} endpoint {kind}', *(f'{x:+.7e}' for x in run.endpoint))
        print('mass momentum energy min_rho min_p gradient_div face_div', *(f'{x:+.7e}' for x in run.state[3:10]))
        print('final global magnetic work', f'{run.steps[-1][-1].stages[-1].work:+.7e}')
        for period, steps in zip(BINS, run.steps):
            for i, field in enumerate(FIELDS):
                values = ' '.join(f'{v*100:+.5f}' for v in change(steps, i))
                print(f'{case}-{mode} {n} {period} {field} {values}')
                print('  cumulative absolute cell changes (%)', *(f'{x*100:.5f}' for x in activity(steps, i)))
            print(f'{case}-{mode} {n} {period} work, heat, deferred (net/absolute)',
                  *(f'{x:+.5e}' for x in energy(steps)))


def export(runs):
    out = csv.writer(sys.stdout)
    out.writerow(['case', 'mode', 'n', 'interval', *Step._fields[:-1], 'stage', 'work', 'kick',
                  'specific_work', 'abs_work', 'heat', 'abs_heat', 'deferred', 'abs_deferred',
                  *(q + '_' + k for q in FIELDS for k in Moment._fields)])
    for key, run in runs.items():
        for period, steps in zip(BINS, run.steps):
            for step in steps:
                for name, s in zip(STAGES, step.stages):
                    out.writerow([*key, period, *step[:-1], name, s.work, s.kick, *s.specific,
                                  *(x for moment in s.fields for x in moment)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--partial', action='store_true', help='allow missing jobs while collecting')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='require agreement with all 18 prior endpoint means')
    mode.add_argument('--csv', action='store_true', help='all substeps and stages, in fractions')
    args = parser.parse_args()
    measured = load(args.partial)
    if args.csv:
        export(measured)
    elif args.check:
        raise SystemExit(0 if agreement(measured) else 1)
    else:
        agreement(measured)
        table(measured)
