"""Closed B-FIT rejection records. No solver, reducer or candidate imports."""

from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
from pathlib import Path
import re

FIT = '4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400'
CASES = '1bb281816f4807683f65a50d19dde58e42672b25d187c616114d602feb723cb2'
INDEX = 'a74d3767f09f02fd8c8191ef70b738b3c51906d428b9964a604892ab504f7f72'
HERE = Path(__file__).resolve().parent
DECIMAL = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
RATIONAL = re.compile(r'([+-]?[0-9]+)/([0-9]+)')


class Rejected(ValueError):
    """Only these labels may satisfy a malformed-export control."""


def need(ok, reason):
    if not ok:
        raise Rejected(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    def unique(items):
        obj = dict(items)
        need(len(obj) == len(items), 'json.duplicate')
        return obj

    def real(token):
        value = Decimal(token)
        rounded = float(token)
        need(value.is_finite() and math.isfinite(rounded)
             and (rounded != 0 or value.is_zero()), 'json.range')
        return value

    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=unique,
                          parse_float=real, parse_constant=real)
    except Rejected:
        raise
    except (ValueError, InvalidOperation, OverflowError, RecursionError) as exc:
        raise Rejected('json.invalid') from exc


def pins(index):
    """Return only the failures, selected by the immutable registry, never the export."""
    raw = (HERE.parent / 'fit' / 'cases.json').read_bytes()
    need(sha(raw) == CASES, 'registry.digest')
    need(sha(index) == INDEX, 'index.digest')
    rows = decode(index)['cases']
    result = {}
    for name, case in decode(raw).items():
        if case['family'] != 'B-FIT' or case['expect'] in ('map', 'admissible'):
            continue
        verdict, digest, _ = rows['om-fit-4b4a48cd-' + name.lower() + '.1']
        need(verdict == case['expect'], 'reference.verdict')
        result[name] = (verdict, digest)
    need(len(result) == 31, 'registry.count')
    return result


def proof_keys(m, n, complete):
    """The extra candidate-only field is itself a closed dictionary."""
    keys = {'norm.R', 'norm.inv'}
    for j in range(n):
        keys.update(f'{key}.{j}' for key in ('size', 'tail', 'vv', 'tau'))
        keys.update(f'unit.{j}.{i}' for i in range(m))
        keys.update(f'R.{j}.{i}' for i in range(j, n))
        keys.update(f'inv.{j}.{i}' for i in range(n))
    if complete:
        keys.update(f'Z.{i}.{j}' for i in range(m) for j in range(m - n))
    return keys


def decimal(text, label):
    need(type(text) is str and DECIMAL.fullmatch(text), label)
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise Rejected(label) from exc
    need(value.is_finite(), label)
    return value


def number(value, path, zero):
    # Test the original coefficient, without binary or working-precision rounding.
    label = 'number:' + path
    if type(value) in (int, Decimal):
        empty = value == 0
    elif type(value) is str and (match := RATIONAL.fullmatch(value)):
        need(match[2].strip('0'), label)
        empty = not match[1].lstrip('+-').strip('0')
    else:
        empty = decimal(value, label).is_zero()
    need(not zero or empty, 'nonzero:' + path)


def bounds(value, path):
    label = 'interval:' + path
    need(type(value) is list and len(value) == 2, label)
    need(decimal(value[0], label) <= decimal(value[1], label), label)


def sequence(value, ref, path):
    need(type(value) is list and len(value) == len(ref), 'shape:' + path)
    for i, (actual, expected) in enumerate(zip(value, ref)):
        yield i, actual, expected, f'{path}[{i}]'


def walk(value, ref, path, rows=None):
    if type(ref) is list:
        for _, item, model, where in sequence(value, ref, path):
            walk(item, model, where)
        return
    if type(ref) is not dict:
        need(type(value) is type(ref) and value == ref, 'identity:' + path)
        return

    # Only unmeasured reference annotations may be omitted. When present
    # their full trees must match, even empty rows and dependency objects.
    optional = {'data': {'raw_L', 'null'}, 'data.constraints': {'null', 'shifted'}}
    keys = set(ref)
    if 'R' in ref:
        keys.add('proof')
    need(type(value) is dict and keys - optional.get(path, set()) <= value.keys() <= keys,
         'keys:' + path)
    for key in sorted(value):
        where = path + '.' + key
        actual = value[key]
        if key == 'proof':
            complete = 'Z' in ref
            m = len(ref['Z']) if complete else rows
            expected = proof_keys(m, len(ref['R']), complete)
            need(type(actual) is dict and actual.keys() == expected, 'keys:' + where)
            for name in sorted(expected):
                bounds(actual[name], where + '.' + name)
        elif key in ('M', 'R', 'Z', 'diagnostic_zero_K'):
            for i, row, target, loc in sequence(actual, ref[key], where):
                for j, x, _, elem in sequence(row, target, loc):
                    number(x, elem, key == 'diagnostic_zero_K' or (key == 'R' and j < i))
        elif key in ('W_squared', 'scales', 'rho', 'scale_bounds'):
            for _, x, _, elem in sequence(actual, ref[key], where):
                if key in ('rho', 'scale_bounds'):
                    bounds(x, elem)
                else:
                    number(x, elem, False)
        elif key == 'kappa_F':
            bounds(actual, where)
        else:
            walk(actual, ref[key], where, len(ref['M']) if 'M' in ref else rows)


def check(case, index, reference, export):
    """Check original bytes and return a structural receipt, or raise Rejected."""
    registry = pins(index)
    need(case in registry, 'case.scope')
    verdict, digest = registry[case]
    need(sha(reference) == digest, 'reference.digest')
    ref = decode(reference)
    need(ref['verdict'] == verdict, 'reference.verdict')
    obj = decode(export)
    need(type(obj) is dict and obj.keys() == {'case', 'manifest', 'data'}, 'wrapper.keys')
    need(obj['case'] == case, 'wrapper.case')
    need(obj['manifest'] == FIT, 'wrapper.manifest')
    walk(obj['data'], ref, 'data')
    return dict(case=case, verdict=verdict, reference_sha256=digest,
                candidate_sha256=sha(export), status='rejection-schema-only')
