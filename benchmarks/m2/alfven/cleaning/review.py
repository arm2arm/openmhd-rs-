"""Audit every old and predictor state on the registered B01 clocks."""
import argparse
from fractions import Fraction
import gzip
import json
from pathlib import Path
import struct

import numpy as np

from replay import compare, require
from scalar import check_step, fit_divergence, source

N = 512
TICKS = 1 << 20


def values(words):
    require(all(len(s) == 16 for s in words), "binary64 words")
    raw = bytes.fromhex(b"".join(words).decode("ascii"))
    return struct.unpack(f">{len(words)}d", raw)


def snapshot(stream, index, header=None):
    if header is None:
        header = stream.readline().split()
    require(len(header) == 5 and header[:3] == [b"SNAPSHOT", str(index).encode(), b"512"],
            "missing endpoint snapshot")
    faces = int(header[3])
    cells, ids, keys = [], [], set()
    for _ in range(N + 2 * faces):
        line = stream.readline()
        if line.startswith(b"CELL "):
            row = line.split()
            require(len(row) == 40, "cell width")
            ids.append(row[1])
            cells.append(values(row[5:24]))
        else:
            row = line.split(None, 8)
            require(len(row) == 9 and row[0] == b"POLYGON" and row[1] == ids[-1]
                    and row[3] in (b"1", b"-1"), "oriented polygon")
            if row[3] == b"1":
                # Images in the native POLYGON stream already follow the trajectory.
                keys.add((row[1], *row[4:8]))
    require(stream.readline() == f"END_SNAPSHOT {index}\n".encode() and len(keys) == faces
            and len(ids) == N and ids == sorted(set(ids)), "snapshot inventory")
    data = np.asarray(cells)
    require(np.isfinite(data).all() and np.all(data[:, 6] > 0), "invalid accepted state")
    return ids, data[:, :3] + data[:, 3:6], data[:, 6], data[:, 7:], keys, values(header[4:])[0]


def prediction(stream, ids, index, first, last):
    require(stream.readline() == f"PREDICTOR {index} {first} {last} {N}\n".encode(),
            "predictor clock or length")
    cells = []
    for owner in ids:
        row = stream.readline().split()
        require(len(row) == 14 and row[:2] == [b"P", owner], "predictor identity or width")
        cells.append(values(row[2:]))
    result = np.asarray(cells)
    require(np.isfinite(result).all(), "nonfinite predictor")
    return result


def find(stream, tag):
    for line in stream:
        if line.startswith(tag):
            return line.split()
    raise ValueError(f"missing {tag!r}")


def intervals(native, predictors, steps, fit=fit_divergence, *, observe=None):
    native.readline()  # The entire native file must match its registered digest.
    native.readline()
    ids, points, volume, old, faces, start = snapshot(native, 0)
    opening = source(volume, old, fit(points, volume, old)[0])
    clock = find(native, b"CLOCK ")
    require(len(clock) == 7 and list(map(int, clock[1:3])) == [20, TICKS], "clock")
    t0, _, _, duration = values(clock[3:])
    require(start == t0 and duration > 0, "window start")
    first = 0
    for index in range(1, steps + 1):
        row = find(native, b"EVENT_STEP ")
        require(len(row) == 16 and list(map(int, row[3:7])) == [steps, 20, TICKS, first],
                "noncontiguous native clock")
        last = int(row[7])
        before, after, dt, weight = values(row[12:16])
        quantum = Fraction(duration) / TICKS
        require(first < last <= TICKS and dt == float((last - first) * quantum)
                and weight == 0.5 * dt and before == float(Fraction(t0) + first * quantum)
                and after == float(Fraction(t0) + last * quantum), "Heun interval")
        header = find(native, b"SNAPSHOT ")
        owners, points, endpoint, accepted, new_faces, time = snapshot(native, index, header)
        require(owners == ids and time == after, "endpoint identity or time")
        star = prediction(predictors, ids, index, first, last)
        div_star, div_end = fit(points, endpoint, star, accepted)
        predicted = source(endpoint, star, div_star)
        result = check_step(dt, old, star, accepted, opening, predicted)
        if observe is not None:
            observe(dt, old, accepted, opening, predicted)
        opening = source(endpoint, accepted, div_end)
        yield dict(result, first=first, last=last, lost=len(faces - new_faces),
                   gained=len(new_faces - faces),
                   volume_change=float(np.max(np.abs(endpoint - volume))))
        first, volume, old, faces = last, endpoint, accepted, new_faces
    require(first == TICKS and predictors.readline() ==
            f"PREDICTORS_END {steps} {first}\n".encode() and not predictors.read(1),
            "incomplete or trailing predictor stream")


def review(directory, cases, name, output, ordered=False):
    fit = fit_divergence
    if ordered:
        from ordered import fit_ordered
        fit = fit_ordered
    case = json.loads(cases.read_text())[name]
    record = json.loads((directory / "receipt.json").read_text())
    hashes = compare(directory, case, record["hashes"]["binary"])
    require(record["name"] == name and record["matched"] is True and hashes == record["hashes"]
            and hashes["comparison_native"] == case["native"]
            and hashes["comparison_checkpoint"] == case["checkpoint"], "native identity")
    with (directory / "native.raw").open("rb") as native, (directory / "predictors.txt").open("rb") as pred:
        rows = list(intervals(native, pred, case["intervals"], fit))
    require(max(r["volume_change"] for r in rows) > 0 and min(r["phi_span"] for r in rows) > 0,
            "stationary cells or constant scalar")
    packet = dict(record=record, intervals=rows)
    if ordered:
        packet["fit"] = "fixed-order-normal-equations"
    body = json.dumps(packet, sort_keys=True, allow_nan=False).encode()
    output.write_bytes(gzip.compress(body, mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("cases", type=Path)
    cli.add_argument("name")
    cli.add_argument("output", type=Path)
    cli.add_argument("--ordered", action="store_true", help="repeat with a fixed elimination order")
    review(**vars(cli.parse_args()))
