#!/usr/bin/env python3
"""REANA payload for one immutable fit comparison or one reducer control."""

import argparse
from copy import deepcopy
from decimal import Decimal
import hashlib
import importlib
import json
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PACKET = HERE.parent / 'fit'
PIN = '4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400'
SCHEMA = 'openmhd-fit-comparison-v1'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False)
            + '\n').encode('ascii')


def write(path, obj):
    with path.open('xb') as f:
        f.write(encode(obj))


def parse(raw, *, candidate_numbers=False):
    def pairs(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError('duplicate JSON key')
        return result

    def finite(token):
        literal = Decimal(token)
        value = float(token)
        if not math.isfinite(value) or (value == 0 and literal != 0):
            raise ValueError('nonfinite or underflowing JSON float')
        # Preserve the token for exact fields. The range check above never
        # supplies the value used in an exact comparison.
        return literal if candidate_numbers else value

    return json.loads(raw, object_pairs_hook=pairs, parse_float=finite, parse_constant=finite)


def verify(path, expected):
    raw = path.read_bytes()
    if sha(raw) != expected:
        raise ValueError('digest mismatch for ' + path.name)
    return raw


def preflight():
    original = verify(PACKET / 'SHA256SUMS', PIN)
    inventory = (HERE / 'SHA256SUMS').read_bytes()
    for root, listing in ((PACKET, original), (HERE, inventory)):
        for row in listing.decode('ascii').splitlines():
            digest, name = row.split('  ')
            verify(root / name, digest)
    sys.path.insert(0, str(PACKET))
    import run
    receipt, _ = run.inputs()  # Includes frozen specification digests and arithmetic settings.
    if receipt['backend'] != 'python' or receipt['manifest'] != PIN:
        raise ValueError('wrong backend or packet')
    for module in ('common', 'enclosures', 'owners', 'assembled'):
        importlib.import_module(module)
    from algebra import load
    cases = load('cases.json')
    controls = parse((HERE / 'negatives.json').read_bytes())
    for item in controls.values():
        case = cases[item['case']]
        if (case.get('order') == 'reverse' or not item['reject']
                or bool(item.get('path')) == bool(item.get('shifts'))):
            raise ValueError('bad reducer control')
    return dict(schema=SCHEMA, comparison=sha(inventory), fit=receipt,
                fit_receipt_sha256=sha(encode(receipt))), cases, controls


def reference(args, receipt, name, case, report):
    from common import exact, require
    directory = args.reference
    require(not (directory / 'failure.json').exists(), 'reference.failure')
    meta = dict(case=name, preflight=receipt['fit'], record=case,
                receipt_sha256=receipt['fit_receipt_sha256'])
    raw = verify(directory / 'input.json', sha(encode(meta)))
    result = dict(case=name, reference_sha256=args.reference_sha256, verdict=case['expect'],
                  input_sha256=sha(raw), status='reference-only')
    status = verify(directory / 'result.json', sha(encode(result)))
    ref = parse(verify(directory / 'reference.json', args.reference_sha256))
    exact(ref['verdict'], case['expect'], 'reference.verdict')
    report.update(input_sha256=sha(raw), result_sha256=sha(status), verdict=case['expect'])
    return ref


def candidate(path, name, report, key):
    from common import exact
    raw = path.read_bytes()
    report[key + '_sha256'] = sha(raw)
    obj = parse(raw, candidate_numbers=True)
    exact(sorted(obj), ['case', 'data', 'manifest'], key + '.schema')
    exact(obj['case'], name, key + '.case')
    exact(obj['manifest'], PIN, key + '.manifest')
    return obj['data']


def compare(review, case, data, ref, peer=None, fixture=False):
    from algebra import load
    from common import exact
    import assembled
    import enclosures
    import owners

    exact(data['verdict'], case['expect'], 'candidate.verdict')
    if case['kind'] in ('fit', 'support'):
        owners.fit(review, case, data, ref, peer, fixture)
    elif case['kind'] == 'adjoint':
        assembled.adjoint(review, case, data, ref)
    else:
        exact(case['kind'], 'control', 'case.kind')
        rec = load('controls.json')[case['input']]
        if rec['type'] == 'projection':
            assembled.projection_control(review, data, ref, rec)
        else:
            enclosures.control(review, data, ref, rec, fixture)


def mutate(item, data, review):
    from algebra import maximum
    from common import ADJOINT, fraction, mat, number, require, vector
    if 'shifts' in item:
        # Both blocks must still pass their individual reference gates.
        for field, i, j, delta in item['shifts']:
            rows = data
            for key in field.split('.'):
                rows = rows[key]
            convert = vector if j is None else mat
            original = convert(rows)
            row, key = (rows, i) if j is None else (rows[i], j)
            row[key] = str(number(row[key]) + number(delta) * max(1, maximum(original)))
            review.array('control.isolated.' + field, convert(rows), original, ADJOINT)
        return
    target = data
    for key in item['path'][:-1]:
        target = target[key]
    key = item['path'][-1]
    old = target[key]
    if 'dyadic' in item:
        # Serialize the specified one-bit perturbation with both integers in full.
        exponent, denominator = item['dyadic']
        require(fraction(old) * (1 << denominator) == (1 << exponent), 'control.dyadic-base')
        target[key] = f'{(1 << exponent) + 1}/{1 << denominator}'
    elif 'set' in item:
        target[key] = item['set']
        require(old != target[key], 'control.no-change')
        if item.get('bare'):
            a, b = fraction(old), fraction(target[key])
            require(a != b and float(a) == float(b), 'control.bare-alias')
    else:
        del target[key]


def negative(item, case, ref, review, report):
    from common import Rejected, Review, exact, require, mat, LIMITS
    data = deepcopy(ref)
    baseline = Review()
    report['baseline'] = dict(errors=baseline.errors, diagnostics=baseline.diagnostics)
    # Only this in-memory reference copy can get synthesized interval witnesses.
    # Check the completed object through the ordinary candidate path before mutation.
    if case['family'] == 'B-FIT':
        compare(Review(), case, data, ref, fixture=True)
    original = encode(data)
    compare(baseline, case, parse(original, candidate_numbers=True), ref)
    if case['kind'] == 'adjoint':
        for name in ('G_error', 'D_clean_error', 'D_LS_error', 'C_error', 'C_G_phi',
                     'C_analytic_grad'):
            baseline.array('fixture.sample.' + name, mat(baseline.diagnostics['sample'][name]),
                           mat(ref['sample'][name]), LIMITS['oracle_internal_scaled'])
        for key in ('C', 'G', 'Kc'):
            measured = baseline.diagnostics['spectra'][key]['measured']
            for name in ('near_count', 'left_excess', 'right_excess'):
                exact(measured[name], ref['spectra'][key][name], 'fixture.' + key + '.' + name)
    report['baseline'].update(status='reference-copy-only', data_sha256=sha(original))
    mutate(item, data, review)
    raw = encode(data)
    if item.get('bare'):
        # Inject a bare decimal token without first converting it to a float.
        quoted = encode(item['set']).strip()
        require(raw.count(quoted) == 1, 'control.ambiguous-token')
        raw = raw.replace(quoted, item['set'].encode('ascii'), 1)
    report.update(mutant_data_sha256=sha(raw), expected_rejection=item['reject'])
    require(report['mutant_data_sha256'] != report['baseline']['data_sha256'], 'control.no-change')
    data = parse(raw, candidate_numbers=True)
    try:
        compare(review, case, data, ref)
    except Rejected as exc:
        report['observed_rejection'] = str(exc)
        exact(str(exc), item['reject'], 'control.wrong-rejection')
        return
    raise ValueError('mutant was accepted')


def execute(args):
    receipt, cases, controls = preflight()
    if args.action == 'preflight':
        raw = verify(args.receipt, args.receipt_sha256)
        if raw != encode(receipt['fit']):
            raise ValueError('original fit preflight mismatch')
        write(args.output, receipt)
        return
    from common import Review, require
    review = Review()
    report = dict(action=args.action, id=args.name, receipt=receipt,
                  receipt_sha256=args.receipt_sha256, reference_sha256=args.reference_sha256,
                  errors=review.errors, diagnostics=review.diagnostics)
    try:
        raw = verify(args.receipt, args.receipt_sha256)
        require(raw == encode(receipt), 'comparison.preflight')
        item = controls[args.name] if args.action == 'control' else None
        name = item['case'] if item else args.name
        case = cases[name]
        report.update(case=name, family=case['family'])
        ref = reference(args, receipt, name, case, report)
        if item:
            negative(item, case, ref, review, report)
            report['status'] = 'reducer-control-only'
        else:
            data = candidate(args.candidate, name, report, 'candidate')
            peer = None
            require(bool(args.peer) == (case.get('order') == 'reverse'), 'peer.required-iff-reverse')
            if args.peer:
                given = name.removesuffix('reverse') + 'given'
                peer = candidate(args.peer, given, report, 'peer')
                # The packet canonicalizes both orders to the identical fit.
                compare(Review(), cases[given], peer, ref)
            compare(review, case, data, ref, peer)
            report['status'] = 'case-comparison-only'
    except Exception as exc:
        write(args.output, dict(report, status='failed', exception=type(exc).__name__,
                                reason=str(exc)))
        raise
    write(args.output, report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_subparsers(dest='action', required=True)
    for action in ('preflight', 'control', 'compare'):
        cmd = command.add_parser(action)
        if action != 'preflight':
            cmd.add_argument('name', help='negative ID for control, packet case ID for compare')
        cmd.add_argument('receipt', type=Path)
        cmd.add_argument('receipt_sha256', help='external pin for the prerequisite receipt')
        if action != 'preflight':
            cmd.add_argument('reference', type=Path, help='original reference output directory')
            cmd.add_argument('reference_sha256', help='external pin for reference.json')
        cmd.add_argument('output', type=Path, help='fresh receipt or report file')
        if action == 'compare':
            cmd.add_argument('candidate', type=Path)
            cmd.add_argument('--peer', type=Path, help='matching given-order export for reverse')
    execute(parser.parse_args())
