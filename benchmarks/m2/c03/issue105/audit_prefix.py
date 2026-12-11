"""Check short fixed-mesh prefixes and reconstruct the native stage exchanges."""

from collections import defaultdict
import json
import math
from pathlib import Path
import struct
import sys


def number(word):
    return struct.unpack('>d', bytes.fromhex(word))[0]


def stages(path):
    with Path(path).open() as f:
        return [s for line in f if (s := line.split()) and s[0] == 'STAGE']


def check_stages(path):
    rows = stages(path)
    assert rows and len(rows) % 2 == 0
    max_residual = 0.
    for i, row in enumerate(rows):
        assert row[1:3] == [str(i // 2 + 1), ('predictor', 'corrector')[i % 2]]
        start, end, dt, cfl, residual, gcl, sweep, density, pressure, *rest = map(number, row[6:])
        assert all(map(math.isfinite, (start, end, dt, cfl, residual, gcl, sweep, density, pressure, *rest)))
        assert end > start and dt == 1 / 6144 and cfl >= dt
        assert density > 0 and pressure > 0 and residual <= 1e-9 and gcl <= 1e-12
        max_residual = max(max_residual, residual)
    return {'stages': len(rows), 'max_projection_residual': max_residual}


def check_faces(initial, trace):
    initial_fields = {}
    for line in Path(initial).read_text().splitlines():
        row = line.split()
        if row[0] == 'CELL':
            v, *gas = map(number, row[5:11])
            b = tuple(map(number, row[15:18]))
            initial_fields[row[1]] = tuple(gas) + tuple(v * a for a in b)
    assert len(initial_fields) == 8**3
    error = 0.
    counts = []
    by_owner = defaultdict(lambda: [[] for _ in range(8)])
    inventory = set()
    count_cells = 0
    with Path(trace).open() as f:
        for line in f:
            row = line.split()
            if row[0] == 'STAGE':
                assert not inventory and not by_owner
            elif row[0] == 'EXCHANGE':
                _, lo, hi, *rest = row
                key = (lo, hi, *rest[:3])
                assert lo < hi and lo in initial_fields and hi in initial_fields and key not in inventory
                inventory.add(key)
                for i, value in enumerate(map(number, rest[3:])):
                    by_owner[lo][i].append(-value)
                    by_owner[hi][i].append(value)
            elif row[0] == 'STAGE_CELL':
                v, *data = map(number, row[2:])
                assert v == 8**-3 and row[1] in initial_fields
                exchanges = by_owner.pop(row[1])
                assert all(len(terms) == 6 for terms in exchanges)
                actual = (*data[:5], *(v * b for b in data[8:11]))
                for start, flux, end in zip(initial_fields[row[1]], exchanges, actual):
                    error = max(error, abs(end - (start + math.fsum(flux))))
                count_cells += 1
                if not by_owner:
                    assert len(inventory) == 3 * 8**3
                    counts.append(count_cells)
                    count_cells = 0
                    inventory.clear()
    assert counts == [8**3, 8**3] and error <= 1e-14
    return {'native_shared_face_count': 3 * 8**3, 'max_absolute_exchange_error': error}


kind, *args = sys.argv[1:]
if kind == 'audit':
    init, trace = args
    result = {**check_stages(trace), **check_faces(init, trace)}
elif kind == 'stages':
    result = check_stages(args[0])
elif kind == 'match':
    actual = stages(args[0])
    assert actual and actual == stages(args[1])[:len(actual)]
    result = {'matching_stage_words': len(actual)}
elif kind == 'diagnostics':
    diagnostics, variant, n = args
    face_rows = [line.split() for line in Path(diagnostics).read_text().splitlines() if line.startswith('FACE ')]
    assert face_rows
    for row in face_rows:
        branches = list(map(int, row[3:10]))
        assert sum(branches) == 3 * int(n)**3
        assert all(math.isfinite(number(word)) for word in row[13:])
        if variant == 'weight-one':
            assert row[10:12] == ['0', '0'] and branches[5] == 0
            assert [number(x) for x in row[13:15]] == [1., 1.]
        else:
            assert branches[5] > 0 and 0. < number(row[13]) < 1.
    result = {'diagnostic_stage_rows': len(face_rows)}
else:
    raise SystemExit('unknown prefix review mode')
print(json.dumps(result, indent=2))
