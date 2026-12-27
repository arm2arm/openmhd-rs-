"""One prospective REANA preflight, retry control or candidate guard per invocation."""

import argparse
import json
from pathlib import Path
import sys

from guard import HERE, SCHEMA, Rejected, bind, check, need, routes, schema


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)
            + '\n').encode('ascii')


def preflight(index):
    cases = routes(index)
    controls = {'pass-' + c: [c, 'pass', 'copy', [], None] for c in cases}
    controls.update(schema.decode((HERE / 'controls.json').read_bytes()))
    need(len(controls) == 36 and sum(v[1] == 'pass' for v in controls.values()) == 6,
         'control.inventory')
    for case, expected, op, path, _ in controls.values():
        need(case in cases and expected and type(path) is list, 'control.spec')
        need(op in ('copy', 'raw', 'rebind', 'rescope', 'swap', 'drop', 'append', 'add', 'set'),
             'control.action')
    sources = {f: schema.sha((HERE / f).read_bytes())
               for f in ('guard.py', 'jobs.py', 'controls.json', 'README.md')}
    return encode(dict(schema='openmhd-fit-retries-v1', python=sys.version, sources=sources,
                       checker_sha256=SCHEMA, manifest=schema.FIT, registry_sha256=schema.CASES,
                       index_sha256=schema.INDEX, cases=cases,
                       controls={k: v[:2] for k, v in controls.items()})), controls


def mutate(obj, op, path, value):
    if op == 'raw':
        raw, needle = encode(obj), path[0].encode('ascii')
        need(raw.count(needle) == 1, 'control.ambiguous')
        return raw.replace(needle, value.encode('ascii'), 1)
    if op == 'swap':
        a, b = path
        trials = obj['data']['attempts']
        trials[a], trials[b] = trials[b], trials[a]
    elif op not in ('copy', 'rebind', 'rescope'):
        parent = obj
        for key in path[:-1]:
            parent = parent[key]
        key = path[-1]
        if op == 'append':
            parent[key].append(value)
        elif op == 'drop':
            del parent[key]
        else:
            if type(parent) is dict:
                need((key in parent) == (op == 'set'), 'control.presence')
            parent[key] = value
    return encode(obj)


def control(spec, index, reference, out):
    case, expected, op, path, value = spec
    bind(case, index, reference)
    data = json.loads(reference)
    need(encode(data) == reference, 'control.round-trip')
    obj = dict(case=case, manifest=schema.FIT, data=data)
    raw = encode(obj)
    baseline = check(case, index, reference, raw)
    (out / 'baseline.json').write_bytes(raw)
    tested = mutate(obj, op, path, value)
    supplied = reference + b'\n' if op == 'rebind' else reference
    name = value if op == 'rescope' else case
    need(op == 'copy' or (name, supplied, tested) != (case, reference, raw), 'control.unchanged')
    (out / 'tested.json').write_bytes(tested)
    if supplied != reference:
        (out / 'wrong-reference.json').write_bytes(supplied)
    try:
        check(name, index, supplied, tested)
        observed = 'pass'
    except Rejected as exc:
        observed = str(exc)
    need(observed == expected, 'control.wrong-result:' + observed)
    return dict(status='retry-control-only', baseline=baseline, supplied_case=name,
                supplied_reference_sha256=schema.sha(supplied), tested_sha256=schema.sha(tested),
                expected=expected, observed=observed)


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
        cmd.add_argument('out', type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    index = args.index.read_bytes()
    receipt, controls = preflight(index)
    if args.action == 'preflight':
        (args.out / 'receipt.json').write_bytes(receipt)
        return
    need(args.receipt.read_bytes() == receipt and schema.sha(receipt) == args.receipt_sha256,
         'preflight.mismatch')
    reference = args.reference.read_bytes()
    if args.action == 'control':
        report = control(controls[args.name], index, reference, args.out)
    else:
        report = check(args.name, index, reference, args.export.read_bytes())
    report.update(action=args.action, id=args.name, receipt_sha256=schema.sha(receipt))
    (args.out / 'report.json').write_bytes(encode(report))


if __name__ == '__main__':
    main()
