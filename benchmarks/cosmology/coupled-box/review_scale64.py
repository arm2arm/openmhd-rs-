"""Reconcile jointly refined mass sampling against same-build 32³ references."""
import gzip
import json
from pathlib import Path
import struct
import sys

from review import build, CASES, digest, HERE, outputs, read, reduction, require
from scale64 import CASES64, REPEATS, sha
from softening import predicted


def sealed_state(path, expected, binary):
    data = path.read_bytes()
    require(len(data) > 168 and data[:16] == b'OPENMHD-RESTART\0'
            and sha(data) == expected and sha(data[:-32]) == data[-32:].hex(),
            'native envelope identity')
    require(struct.unpack_from('<6Q', data, 16) == (
            0x4d3243330000000b, len(data)-64, 0x4d32433300000016,
            0x4d32433300000001, 0, 32)
            and struct.unpack_from('<Q', data, 96) == (32,)
            and data[104:136].hex() == binary, 'format and executable fingerprint')
    return data[:104] + data[136:-32]


def review(root, preflight):
    old = HERE.parents[2]/'tests/reference/c2_coupled_box'
    gate = read(old/'b6d8eb52f5/softening.json')
    require(gate['passed'] and read(old/'017de8dcdf/spacing.json')['passed'], 'prior checks')
    pins = build(root, 'eps32-n32')
    pins.update(script=digest(HERE/'scale64.py'), protocol=digest(HERE/'SCALE64.md'))
    commands = read(root/'coupled-build/state/outputs/outputs/build.json')['commands']
    require(pins['source'].startswith('7e65652123') and
            all('large-geometry-budget' in c['cmd'] for c in commands[2:]), 'capacity build')
    CASES.update({**CASES64, **REPEATS})
    repeat = {}
    for key in REPEATS:
        row = reduction(root, key, pins, 8)
        prior = gate['runs'][key]
        row['checks']['steps_sha256'] = row['steps_sha256'] == prior['steps_sha256']
        require(pins['binary'] != gate['build']['binary'], 'independent releases')
        for part, field in [('middle', 'midpoint_sha256'), ('end', 'final_sha256')]:
            path = Path('c2-'+key)/(part+'.chk')
            current = sealed_state(root/path, row[field], pins['binary'])
            original = sealed_state(root.parent/'b6d8eb52f5'/path, prior[field], gate['build']['binary'])
            row['checks'][part+'_state'] = current == original
            row[part+'_proof'] = dict(compared_bytes=len(current), state_sha256=sha(current),
                                       original_file=prior[field], original_state_sha256=sha(original))
        repeat[key] = row
    ok = all(all(v['checks'].values()) for v in repeat.values())
    require(len({v['workflow'] for v in repeat.values()}) == len(repeat), 'duplicate control')
    controls = dict(passed=ok, build=pins, runs=repeat,
                    original_binary=gate['build']['binary'],
                    comparison=digest(HERE/'CHECKPOINTS.md'))
    if preflight:
        return controls, {}
    require(ok and controls == read(root/'repeats32.json'), 'preflight changed')
    runs, histories = {}, {}
    for key, config in CASES64.items():
        folder = root/('c2-'+key)
        row = reduction(root, key, pins, 8)
        out, uid = outputs(folder)
        reference = repeat[key.replace('-n64', '-n32')]
        args = reference['config'].copy()
        require(args[1] == '32' and uid == row['workflow'], 'parent or workflow')
        args[1] = '64'
        require(row['config'] == args, 'only joint mass sampling may change')
        window, growth = predicted(config[-1])
        row.update(peak_kib=read(out/'run.json')['peak_kib'],
                   signed_error=[u/v-1 for u, v in zip(row['growth'], row['target'])],
                   spline_window=window, pressureless_growth=growth,
                   pressureless_residual=[u/growth-1 for u in row['growth']],
                   sampling_change=[u/v-1 for u, v in zip(row['growth'], reference['growth'])],
                   parent_workflow=reference['workflow'])
        row['checks']['individual_pairs'] = row['peak_groups'] == 0 and row['peak_pairs'] > 0
        runs[key] = row
        histories[key] = (out/'steps.csv').read_text()
    require(len({v['workflow'] for v in runs.values()}) == len(runs), 'duplicated case')
    step = [u/v-1 for u, v in zip(runs['eps32-n64']['growth'], runs['eps32-n64-half']['growth'])]
    checks = dict(cases=all(all(v['checks'].values()) for v in runs.values()),
                  step=max(map(abs, step)) < 0.001)
    return dict(passed=all(checks.values()), checks=checks, build=pins,
                runs=runs, step_change=step), histories


if __name__ == '__main__':
    source, dest = map(Path, sys.argv[1:3])
    preflight = sys.argv[3:] == ['--preflight']
    report, series = review(source, preflight)
    dest.write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
    if preflight:
        for key, row in report['runs'].items():
            print(key, row['checks'])
        raise SystemExit(0 if report['passed'] else 1)
    dest.with_suffix('.csv.json.gz').write_bytes(
        gzip.compress(json.dumps(series, sort_keys=True).encode(), mtime=0))
    for k, row in report['runs'].items():
        print(k, row['seconds'], row['peak_kib'], row['signed_error'], row['checks'])
    print(report['step_change'], report['checks'])
    if not report['passed']:
        raise SystemExit(1)
