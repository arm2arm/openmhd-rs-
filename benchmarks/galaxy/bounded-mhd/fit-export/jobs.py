"""Prospective single-job payloads. Control fixtures never enter the check action."""

import argparse
import json
from pathlib import Path
import sys

from schema import CASES, FIT, HERE, INDEX, Rejected, check, decode, need, pins, sha


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)
            + '\n').encode('ascii')


def preflight(index):
    cases = pins(index)
    controls = {'pass-' + case: [case, 'pass', 'copy', [], None] for case in cases}
    more = decode((HERE / 'controls.json').read_bytes())
    need(not controls.keys() & more.keys(), 'control.collision')
    controls.update(more)
    need(len(controls) == 76 and sum(v[1] == 'pass' for v in controls.values()) == 34,
         'control.inventory')
    for case, expected, op, path, _ in controls.values():
        need(case in cases and expected and type(path) is list, 'control.spec')
        need(op in ('copy', 'minimal', 'rebind', 'raw', 'add', 'drop', 'append', 'set'),
             'control.action')
    sources = {f: sha((HERE / f).read_bytes())
               for f in ('schema.py', 'jobs.py', 'controls.json', 'README.md')}
    return encode(dict(schema='openmhd-fit-rejection-v1', python=sys.version, sources=sources,
                       manifest=FIT, registry_sha256=CASES, index_sha256=INDEX, cases=cases,
                       controls={k: v[:2] for k, v in controls.items()})), controls


def witness(m, n, complete):
    # Structural stand-ins only. Use literal fixture dimensions independently
    # of the reference-driven checker. No claim that these intervals enclose QR.
    names = ['norm.R', 'norm.inv']
    for i in range(n):
        names.extend([f'size.{i}', f'tail.{i}', f'vv.{i}', f'tau.{i}'])
        for j in range(n):
            names.append(f'inv.{i}.{j}')
            if i <= j:
                names.append(f'R.{i}.{j}')
    for i in range(m):
        names.extend(f'unit.{j}.{i}' for j in range(n))
        if complete:
            names.extend(f'Z.{i}.{j}' for j in range(m - n))
    return {key: ['1', '1'] for key in names}


def fixture(case, reference):
    data = json.loads(reference)  # Already digest-bound by the control, never a submission.
    if case in ('control-kappa', 'control-rho'):
        data['audit']['proof'] = witness(3, 2, True)
    elif case in ('support-thin-A', 'support-thin-phi'):
        channels = 3 if case.endswith('-A') else 1
        for trial in data['attempts']:
            trial['audit']['fit']['proof'] = witness(12 * channels, 10 * channels, False)
    return dict(case=case, manifest=FIT, data=data)


def change(obj, op, path, value):
    if op == 'raw':
        raw, needle = encode(obj), path[0].encode('ascii')
        need(raw.count(needle) == 1, 'control.ambiguous')
        return raw.replace(needle, value.encode('ascii'), 1)
    if op == 'minimal':
        del obj['data']['raw_L']
        for k in ('null', 'shifted'):
            del obj['data']['constraints'][k]
    elif op not in ('copy', 'rebind'):
        parent = obj
        for key in path[:-1]:
            parent = parent[key]
        key = path[-1]
        if op == 'append':
            parent[key].append(value)
        elif op == 'drop':
            del parent[key]
        else:
            if op == 'add':
                need(key not in parent, 'control.existing')
            elif type(parent) is dict:
                need(key in parent, 'control.missing')
            parent[key] = value
    return encode(obj)


def control(spec, index, reference, out):
    case, expected, op, path, value = spec
    need(sha(reference) == pins(index)[case][1], 'control.reference')
    obj = fixture(case, reference)
    baseline = encode(obj)
    report = check(case, index, reference, baseline)
    (out / 'baseline.json').write_bytes(baseline)
    tested = change(obj, op, path, value)
    supplied = reference + b'\n' if op == 'rebind' else reference
    need(op == 'copy' or tested != baseline or supplied != reference, 'control.unchanged')
    (out / 'tested.json').write_bytes(tested)
    if supplied != reference:
        (out / 'wrong-reference.json').write_bytes(supplied)
    try:
        check(case, index, supplied, tested)
        observed = 'pass'
    except Rejected as exc:
        observed = str(exc)
    need(observed == expected, 'control.wrong-result:' + observed)
    return dict(status='schema-control-only', baseline=report, tested_sha256=sha(tested),
                supplied_reference_sha256=sha(supplied), expected=expected, observed=observed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('preflight', 'control', 'check'):
        cmd = commands.add_parser(action)
        cmd.add_argument('index', type=Path)
        if action != 'preflight':
            cmd.add_argument('name')
            cmd.add_argument('reference', type=Path)
            cmd.add_argument('receipt', type=Path)
            cmd.add_argument('receipt_sha256')
        if action == 'check':
            cmd.add_argument('export', type=Path)
        cmd.add_argument('out', type=Path, help='fresh output directory')
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    index = args.index.read_bytes()
    receipt, controls = preflight(index)
    if args.action == 'preflight':
        (args.out / 'receipt.json').write_bytes(receipt)
        return
    need(args.receipt.read_bytes() == receipt and sha(receipt) == args.receipt_sha256,
         'preflight.mismatch')
    reference = args.reference.read_bytes()
    if args.action == 'control':
        report = control(controls[args.name], index, reference, args.out)
    else:
        report = check(args.name, index, reference, args.export.read_bytes())
    report.update(action=args.action, id=args.name, receipt_sha256=sha(receipt))
    (args.out / 'report.json').write_bytes(encode(report))


if __name__ == '__main__':
    main()
