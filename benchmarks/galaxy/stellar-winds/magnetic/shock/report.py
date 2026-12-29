"""Read the shock evidence, compare with the frozen controls and reduce all profiles."""

import argparse
import ast
import math
import re
from typing import NamedTuple

from prepare import HERE, SERIES, commands, script, sha

BINARY = 'b5e143cdb550ee4b118e7ff3d1cd56168605ecccad620d44a86b758ea10b040b'
HISTORY = '6090f52431b06e51fc5801d8f42b64547b96640de6b90aee8dde128de3bea771'
ROWS = HERE / 'rows'
WINDOWS = ('primary', 'core', 'shoulder', 'outer')
QUANTITIES = ('rho', 'p', 'Bz')
FLAG = 0.005


class Window(NamedTuple):
    volume: float
    bias: tuple
    mae: tuple
    ratio: float


class State(NamedTuple):
    time: float
    steps: int
    retries: int
    mass: float
    momentum: float
    energy: float
    rho_min: float
    p_min: float
    fit: float
    face: float
    missed: int
    linear: int
    windows: dict


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(label, command, group):
    data = (ROWS / (label + '.txt')).read_bytes()
    name, checksum, log = data.split(b'\n', 2)
    require(name.decode() == f'om26-ms-{group}9cbae887-{label}.1', label + ' workflow')
    require(checksum.decode() == sha(script(command, BINARY).encode()) + '  execute.sh', label + ' command')
    progress, receipt = log.split(b'--- REANA receipt ---\n')
    receipt = receipt.decode().splitlines()
    require(receipt[-4] == BINARY + '  solver' and receipt[-2:] == ['status 0', sha(progress) + '  progress'],
            label + ' receipt')
    text = progress.decode()
    test = command.split()[-1]
    require(text.startswith(f'\nrunning 1 test\ntest {test} ... ') and
            text.count('test result: ok. 1 passed; 0 failed; 0 ignored;') == 1, label + ' test')
    return text


def receipts(partial):
    # Finish checking the archived jobs before judging any measured numerical limits.
    controls = {k: read(k, cmd, 'c') for k, cmd in commands('controls')}
    runs = {k: read(k, cmd, '') for k, cmd in commands('profiles')
            if not partial or (ROWS / (k + '.txt')).exists()}
    return controls, runs


def reference():
    historical = (HERE.parent / 'heat' / 'unit.txt').read_bytes()
    require(sha(historical) == HISTORY, 'archived shock rows changed')
    means = {}
    for n, warm, values in re.findall(r'shock (\d+) heat (true|false) (\[.*?\])', historical.decode()):
        means['heat' if warm == 'true' else 'force', int(n)] = ast.literal_eval(values)
    require(len(means) == 6 and all(len(row) == 3 for row in means.values()), 'reference inventory')
    return means


def numbers(values):
    result = tuple(map(float, values))
    require(all(map(math.isfinite, result)), 'non-finite diagnostic')
    return result


def window(line, name):
    marker, label, *values = line.split()
    require((marker, label, len(values)) == ('WINDOW', name, 8), name + ' fields')
    data = numbers(values)
    w = Window(data[0], data[1:4], data[4:7], data[7])
    require(w.volume > 0 and all(abs(b) <= m + 1e-12 for b, m in zip(w.bias, w.mae)), name + ' means')
    require(abs((1 + w.bias[2]) / (1 + w.bias[0]) - 1 - w.ratio) < 1e-12, name + ' field ratio')
    return w


def parse(text, mode, n):
    """The first two snapshots do not change the adaptive step endpoints."""
    lines = text.split(' ... START ')[1].splitlines()
    m, size, nx, length, cfl, mass, energy, failed = lines[0].split()
    box = 9 if mode == 'long' else 6
    require((m, int(size), int(nx), float(length), float(cfl)) ==
            (mode, n, box * n // 6, box, 0.15 if mode == 'half' else 0.3), 'case identity')
    require(int(failed) == 0 and math.isclose(float(mass), box * (48 / n) ** 2, rel_tol=1e-10)
            and numbers([energy])[0] > 0, 'initial state')
    require(lines[16] == 'ok' and text.count('STATE ') == 3 and text.count('WINDOW ') == 12, 'profile inventory')
    states = []
    for i, t in enumerate((0.3, 0.45, 0.6)):
        offset = 1 + 5 * i
        kind, *data = lines[offset].split()
        require(kind == 'STATE' and len(data) == 12, 'state fields')
        zones = {k: window(lines[offset + j], k) for j, k in enumerate(WINDOWS, start=1)}
        s = State(float(data[0]), int(data[1]), int(data[2]), *numbers(data[3:10]),
                  int(data[10]), int(data[11]), zones)
        require(t <= s.time <= min(t + 0.05, 0.6) and s.steps > (states[-1].steps if states else 0),
                'time and step sequence')
        require(s.missed == 0 and min(s.rho_min, s.p_min) > 0 and min(s.fit, s.face) >= 0, 'admissibility')
        main, core, side = (zones[key] for key in WINDOWS[:3])
        require(math.isclose(main.volume, core.volume + side.volume, rel_tol=1e-12), 'window volume')
        for q in ('bias', 'mae'):
            for a, b, c in zip(getattr(main, q), getattr(core, q), getattr(side, q)):
                require(abs(a - (b * core.volume + c * side.volume) / main.volume) < 1e-12, 'window union')
        states.append(s)
    end = states[-1]
    require(max(abs(end.mass), end.momentum) <= 1e-10, 'mass or momentum')
    require(mode == 'force' or abs(end.energy) <= 1e-10, 'heated energy')
    return states


def profiles(partial=False):
    _, runs = receipts(partial)
    rows = {}
    for label, text in runs.items():
        mode, size = label.split('-')
        key = mode, int(size)
        try:
            rows[key] = parse(text, *key)
        except ValueError as exc:
            raise ValueError(f'{label} failed {exc}') from exc
    if ('heat', 96) in rows and ('force', 96) in rows:
        with_heat = rows['heat', 96][-1].windows['primary'].bias
        without = rows['force', 96][-1].windows['primary'].bias
        require(max(map(abs, with_heat)) < 0.05 and abs(with_heat[1]) < abs(without[1]), 'N=96 regression')
    return rows


def agreement(rows):
    """Report each reference discrepancy without suppressing any other series."""
    expected = reference()
    failures = []
    count = 0
    for key, target in expected.items():
        if key not in rows:
            continue
        measured = rows[key][-1].windows['primary'].bias
        for quantity, new, old in zip(QUANTITIES, measured, target):
            count += 1
            if abs(new - old) > 0.00005:
                failures.append(f'{key[0]}-{key[1]} {quantity} measured {new:+.8f}, '
                                f'reference {old:+.4f}, difference {new-old:+.8f}')
    verdict = 'FAIL' if failures else 'PASS' if count == 18 else 'incomplete'
    print(f'Archived N ≥ 192 comparison {verdict} ({len(failures)} of {count} outside ±0.00005)')
    for failure in failures:
        print('  ' + failure)
    return verdict == 'PASS'


def triple(values):
    return ' / '.join(f'{v * 100:+.3f}' for v in values)


def show(rows):
    primary = {k: states[-1].windows['primary'].bias for k, states in rows.items()}
    print(f'4 controls verified, {len(rows)}/14 profiles checked')
    print('| Series | N | Steps | ρ / p / Bz (%) | Bz per mass (%) | ΔE/E | Fit / face |')
    print('| --- | ---: | ---: | ---: | ---: | ---: | ---: |')
    for (mode, n), states in rows.items():
        s = states[-1]
        w = s.windows['primary']
        print(f'| {mode} | {n} | {s.steps} | {triple(w.bias)} | {100*w.ratio:+.3f} | '
              f'{s.energy:+.3e} | {s.fit:.3e} / {s.face:.3e} |')
    if not rows:
        return
    ends = [s[-1] for s in rows.values()]
    heated = [s[-1] for (m, _), s in rows.items() if m != 'force']
    print(f'Maximum absolute mass {max(abs(s.mass) for s in ends):.3e}, '
          f'momentum {max(s.momentum for s in ends):.3e}, '
          f'heated energy {max((abs(s.energy) for s in heated), default=math.nan):.3e}')
    for mode, sizes in SERIES.items():
        if all((mode, n) in rows for n in sizes):
            series = [primary[mode, n] for n in sizes]
            decreasing = [q for q, x in zip(QUANTITIES, zip(*series))
                          if all(abs(a) > abs(b) for a, b in zip(x, x[1:]))]
            print(f'{mode} decreases at every refinement for {", ".join(decreasing) or "none"}')
    if ('heat', 384) in rows:
        for mode in ('heat', 'half', 'long'):
            if (mode, 384) not in rows:
                continue
            end = rows[mode, 384][-1].windows
            if mode != 'heat':
                flag(mode + ' minus heat', end['primary'].bias, primary['heat', 384])
            flag(mode + ' core minus shoulder', end['core'].bias, end['shoulder'].bias)


def flag(label, a, b):
    shifts = [x - y for x, y in zip(a, b)]
    flagged = [q for q, x in zip(QUANTITIES[1:], shifts[1:]) if abs(x) >= FLAG]
    print(f'N=384 {label} {triple(shifts)} pp, flags {", ".join(flagged) or "none"}')


def csv_profiles(rows):
    import csv
    import sys

    out = csv.writer(sys.stdout)
    out.writerow(['mode', 'n', *State._fields[:-1], 'window', 'volume', *QUANTITIES,
                  'mae_rho', 'mae_p', 'mae_Bz', 'Bz_over_rho_bias'])
    for (mode, n), states in rows.items():
        for s in states:
            for name, w in s.windows.items():
                out.writerow([mode, n, *s[:-1], name, w.volume, *w.bias, *w.mae, w.ratio])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--receipts', action='store_true', help='verify jobs and checksums alone')
    mode.add_argument('--check-archive', action='store_true', help='exit 1 for any discrepancy or missing reference')
    mode.add_argument('--csv', action='store_true', help='all diagnostics as fractions, including intermediate times')
    parser.add_argument('--partial', action='store_true', help='allow missing profiles during collection')
    args = parser.parse_args()
    if args.receipts:
        controls, runs = receipts(args.partial)
        print(f'Checked {len(controls)}/4 controls and {len(runs)}/14 profile receipts, binary {BINARY}')
    else:
        measured = profiles(args.partial)
        if args.csv:
            csv_profiles(measured)
        elif args.check_archive:
            raise SystemExit(0 if agreement(measured) else 1)
        else:
            agreement(measured)
            show(measured)
