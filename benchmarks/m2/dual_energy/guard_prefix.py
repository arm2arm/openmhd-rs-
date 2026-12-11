"""Write the native solver trace and stop at the first differing reference record."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys


def receipt(path, **facts):
    facts['utc'] = datetime.now(timezone.utc).isoformat()
    path.with_suffix('.tmp').write_text(json.dumps(facts, indent=2) + '\n')
    path.with_suffix('.tmp').replace(path)


def guard(stream, trace, expected, receipts):
    labels = (b'STAGE ', b'DUAL ')
    rows = iter(expected)
    next_row = next(rows)
    matched = 0
    for line in stream:
        trace.write(line)
        trace.flush()
        if line.startswith(labels):
            if next_row is not None:
                if line != next_row:
                    receipt(receipts / 'difference.json', matched=matched,
                            expected=next_row.decode('ascii'), actual=line.decode('ascii', errors='replace'))
                    raise ValueError(f'Prefix differs at record {matched + 1}')
                matched += 1
                next_row = next(rows, None)
                if next_row is None:
                    receipt(receipts / 'prefix-pass.json', matched=matched)
            if line.startswith(b'DUAL 1 corrector '):
                receipt(receipts / 'solver-start.json', matched=matched)
            if line.startswith(b'DUAL 1331 corrector '):
                if next_row is not None:
                    raise ValueError('Reached step 1331 with an incomplete prefix')
                receipt(receipts / 'passed-1330.json', matched=matched)
                # Filesystem-sized buffers can hold the remaining stage
                # records until the solver writes its endpoint. Publish each
                # available block so observers can still track progress.
                while chunk := stream.read1(65536):
                    trace.write(chunk)
                    trace.flush()
                return
    if next_row is not None:
        receipt(receipts / 'difference.json', matched=matched, expected=next_row.decode('ascii'), actual='EOF')
        raise ValueError('Solver ended before the reference prefix')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('motion', choices=('fixed', 'rigid-rest'))
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    folder = args.folder
    freeze = json.loads((folder / 'amendment.json').read_text())
    reference = freeze['identity']['references'][args.motion]
    data = (folder / 'reference-prefix.txt').read_bytes()
    if hashlib.sha256(data).hexdigest() != reference['prefix_sha256']:
        raise ValueError('Reference prefix digest differs from the amendment')
    expected = data.splitlines(keepends=True)
    if len(expected) != reference['records']:
        raise ValueError('Reference prefix length differs from the amendment')
    with (folder / 'trace.txt').open('xb') as trace:
        guard(sys.stdin.buffer, trace, expected, folder)


if __name__ == '__main__':
    main()
