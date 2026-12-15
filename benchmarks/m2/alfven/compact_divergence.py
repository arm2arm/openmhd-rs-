"""Replay the arithmetic-face divergence of the field and the sampled exact wave."""

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import struct


ARCHIVE = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave/compact-split-20261215/summary.json"
DIGEST = "caa4459cc42eb5c6fb2b7c163ffa950124909dd570421c56d7cec7f7565b5407"
LIMIT = 2.e-11
AXES = range(3)


def require(test, label):
    if not test:
        raise ValueError(label)


def vector(words):
    values = struct.unpack(f">{len(words)}d", bytes.fromhex(b"".join(words).decode("ascii")))
    require(all(map(math.isfinite, values)), "nonfinite cell or polygon")
    return values


def delta(a, b):
    return tuple(a[k]-b[k] for k in AXES)


def area(vertices):
    require(len(vertices) >= 3, "short polygon")
    edges = [delta(point, vertices[0]) for point in vertices[1:]]
    return tuple(.5*math.fsum(a[k-2]*b[k-1]-a[k-1]*b[k-2] for a, b in zip(edges, edges[1:]))
                 for k in AXES)


def endpoint(lines, expected):
    cells, faces, surrounds = {}, defaultdict(list), defaultdict(list)
    for row in lines:
        words = row.split()
        if words[0] == b"CELL":
            owner = words[1]
            require(len(words) == 40 and owner not in cells, "unique cell")
            z = vector(words[5:])
            require(z[6] > 0, "positive volume")
            cells[owner] = z
        elif words[0] == b"POLYGON":
            owner, peer = words[1], words[4]
            require(owner in cells and len(words) == 9+3*int(words[8]), "polygon owner and size")
            v = vector(words[9:])
            normal = area([v[j:j+3] for j in range(0, len(v), 3)])
            faces[words[2]].append((owner, peer, int(words[3]), normal))
            surrounds[owner].append((peer, normal))
    require(len(cells) == 512 and set(cells) == set(surrounds), "complete volume cover")
    for pair in faces.values():
        require(len(pair) == 2, "paired face")
        (i, j, s, a), (u, v, t, b) = pair
        require(i == v and j == u and s == -t and abs(s) == 1
                and math.hypot(*(x+y for x, y in zip(a, b))) <= LIMIT, "opposite orientations")
    fields = {i: (z[16:19], z[26:29], delta(z[16:19], z[26:29])) for i, z in cells.items()}
    errors, values = [], []
    for i, z in cells.items():
        around = surrounds[i]
        require(max(abs(math.fsum(n[k] for _, n in around)) for k in AXES) <= LIMIT, "closed polygon fan")
        native, analytic, residual = [
            .5 * math.fsum(n[k]*(fields[i][m][k]+fields[j][m][k]) for j, n in around for k in AXES)/z[6]
            for m in AXES]
        errors.append(max(abs(native-z[33]), abs(native-analytic-residual)))
        values.append((z[6], native, analytic, residual))
    volume = math.fsum(v[0] for v in values)
    require(abs(volume-1.) <= LIMIT and max(errors) <= LIMIT, "cell divergence or linearity")
    squares = [math.fsum(v[0]*v[k]**2 for v in values)/volume for k in (1, 2, 3)]
    cross = 2*math.fsum(v[0]*v[2]*v[3] for v in values)/volume
    mismatch = abs(squares[0]-squares[1]-squares[2]-cross)
    require(mismatch <= LIMIT and abs(math.sqrt(squares[0])-expected) <= LIMIT, "RMS or cross term")
    return dict(cells=len(cells), faces=len(faces), native=math.sqrt(squares[0]),
                analytic=math.sqrt(squares[1]), residual=math.sqrt(squares[2]), twice_cross=cross,
                max_cell_error=max(errors), square_error=mismatch)


def measure(raw, record):
    require(hashlib.sha256(raw).hexdigest() == record["raw_sha256"]
            and len(raw) == record["native_bytes"], "native trace digest")
    rows = iter(raw.splitlines())
    result = {}
    for step, name in enumerate(("initial", "final")):
        first = next(line for line in rows if line.startswith(b"SNAPSHOT "))
        require(first.split()[1] == str(step).encode(), "snapshot order")
        block = []
        for line in rows:
            if line == f"END_SNAPSHOT {step}".encode():
                break
            block.append(line)
        else:
            raise ValueError("unclosed snapshot")
        result[name] = endpoint(block, record[name]["divergence_rms"]["face_mean"])
    return result


def read_case(directory, task):
    key, record = task
    return key, measure((directory / key / "stdout.raw").read_bytes(), record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "one worker per trace at most")
    summary = ARCHIVE.read_bytes()
    require(hashlib.sha256(summary).hexdigest() == DIGEST, "registered comparison")
    data = json.loads(summary)
    tasks = [(f"{arm}-{pair}", row[arm]) for pair, row in data["pairs"].items() for arm in data["modes"]]

    with ProcessPoolExecutor(args.workers) as pool:
        results = dict(pool.map(read_case, [args.directory]*len(tasks), tasks))
    require(len(results) == 12, "complete comparison")
    report = dict(schema="m2c-compact-arithmetic-face-v1", summary_sha256=DIGEST, results=results)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
