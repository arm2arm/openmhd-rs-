#!/usr/bin/env python3
"""Single-case REANA entry points. No submission, production solver or evolution."""

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import platform
import sys

HERE = Path(__file__).resolve().parent
os.environ['MPMATH_NOGMPY'] = '1'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x', encoding='ascii') as f:
        json.dump(data, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def packed(x):
    import mpmath as mp
    if isinstance(x, mp.matrix):
        return [[packed(x[i, j]) for j in range(x.cols)] for i in range(x.rows)]
    if isinstance(x, mp.mpf):
        if not mp.isfinite(x):
            raise ValueError('nonfinite oracle output')
        return mp.nstr(x, 65)
    if isinstance(x, Fraction):
        return str(x)
    if isinstance(x, dict):
        return {k: packed(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [packed(v) for v in x]
    return x


def inputs():
    manifest = HERE / 'SHA256SUMS'
    for row in manifest.read_text().splitlines():
        expected, name = row.split('  ')
        if sha(HERE / name) != expected:
            raise ValueError('packet hash mismatch for ' + name)
    freeze = json.loads((HERE / 'freeze.json').read_text())
    for name, expected in freeze['sources'].items():
        if sha(HERE.parents[3] / name) != expected:
            raise ValueError('design source hash mismatch for ' + name)
    runtime = freeze['runtime']
    for name, value in runtime['threads'].items():
        os.environ[name] = value
    import mpmath as mp
    if mp.__version__ != runtime['mpmath'] or not sys.float_info.rounds == 1:
        raise ValueError('unexpected arithmetic environment')
    if sys.float_info.radix != 2 or sys.float_info.mant_dig != 53:
        raise ValueError('binary64 required')
    mp.mp.dps = runtime['decimal_digits']
    # Import the complete case graph during the prerequisite workflow too.
    import fit
    import adjoint
    import compare  # Compile and import the reducer in the matching preflight.
    receipt = dict(manifest=sha(manifest), schema=freeze['schema'], python=sys.version,
                   mpmath=mp.__version__, backend=mp.libmp.BACKEND, machine=platform.machine(),
                   threads=runtime['threads'], epochs=freeze['epochs'])
    return receipt, dict(fit=fit.owner, support=fit.support, control=fit.control,
                         adjoint=adjoint.global_case)


def execute(args):
    receipt, handlers = inputs()
    if args.action == 'preflight':
        write(args.receipt, receipt)
        return
    if json.loads(args.receipt.read_text()) != receipt:
        raise ValueError('preflight does not match packet or runtime')
    case = json.loads((HERE / 'cases.json').read_text())[args.case]
    args.directory.mkdir(exist_ok=False, parents=True)
    metadata = dict(case=args.case, preflight=receipt, record=case,
                    receipt_sha256=sha(args.receipt))
    write(args.directory / 'input.json', metadata)
    try:
        result = handlers[case['kind']](case)
        encoded = packed(result)
        output = args.directory / 'reference.json'
        write(output, encoded)
        if result['verdict'] != case['expect']:
            raise ValueError(f"expected {case['expect']}, got {result['verdict']}")
        write(args.directory / 'result.json',
              dict(case=args.case, reference_sha256=sha(output), verdict=result['verdict'],
                   input_sha256=sha(args.directory / 'input.json'), status='reference-only'))
    except Exception as exc:
        write(args.directory / 'failure.json', dict(error=type(exc).__name__, detail=str(exc)))
        raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='action', required=True)
    check = cmd.add_parser('preflight')
    check.add_argument('receipt', type=Path)
    ref = cmd.add_parser('reference')
    ref.add_argument('case')
    ref.add_argument('receipt', type=Path)
    ref.add_argument('directory', type=Path)
    execute(parser.parse_args())
