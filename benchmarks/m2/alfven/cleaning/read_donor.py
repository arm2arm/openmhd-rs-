"""Read the pinned W40 native data and compare every registered donor rate."""
import argparse
import gzip
import json
import os
from pathlib import Path

import numpy as np

from advective_archive import ARCHIVE, BINARY, check_frame
from check_advective import ORIGINS, moved, read_stage
from donor import check_stage, motion
from origin import BOOSTS, TICKS, checkpoint
from origin_archive import SIZE
from replay import compare, require, sha
from review import find, prediction, values


def geometry(stream, index, owners, lookup, velocities, boost, *, assemble=motion):
    row = find(stream, b"SNAPSHOT ")
    n, m = len(owners), int(row[3])
    require(len(row) == 5 and int(row[1]) == index and int(row[2]) == n and m > n, "snapshot identity")
    cells, turns, left, right, images, counts, encoded = [], [], [], [], [], [], []
    paired = [None]*m
    for _ in range(n+2*m):
        line = stream.readline()
        if line.startswith(b"CELL "):
            parts = line.split()
            require(len(parts) == 40 and parts[1] == owners[len(cells)], "cell identity")
            turns.append(tuple(map(int, parts[2:5])))
            cells.append(values(parts[5:24]))
            continue
        parts = line.split(None, 9)
        require(len(parts) == 10 and parts[0] == b"POLYGON" and parts[1] == owners[len(cells)-1],
                "face identity")
        idx, sign = int(parts[2]), int(parts[3])
        image = tuple(map(int, parts[5:8]))
        i, j, count = len(cells)-1, lookup[parts[4]], int(parts[8])
        require(0 <= idx < m and count >= 3 and sign in (-1, 1), "face header")
        if sign == 1:
            require(paired[idx] is None and i < j, "positive-side ownership")
            paired[idx] = (j, i, tuple(-k for k in image), count)
            left.append(i)
            right.append(j)
            images.append(image)
            counts.append(count)
            encoded.append(parts[9])
        else:
            require(paired[idx] == (i, j, image, count), "opposite incidence")
            paired[idx] = False
    require(all(v is False for v in paired) and len(left) == m and len(cells) == n
            and stream.readline() == f"END_SNAPSHOT {index}\n".encode(), "complete face inventory")
    vertices = np.frombuffer(bytes.fromhex(b"".join(encoded).decode("ascii")), dtype=">f8").reshape(-1, 3)
    cells = np.asarray(cells)
    turns = np.asarray(turns)
    left, right = np.asarray(left), np.asarray(right)
    images = np.asarray(images)+turns[right]-turns[left]
    mesh = assemble(cells[:, :3], cells[:, 3:6], cells[:, 6], velocities, boost,
                    left, right, images, np.asarray(counts), vertices, turns=turns)
    return cells[:, :3]+cells[:, 3:6], cells[:, 6], cells[:, 7:], mesh


def pairs(native, predictors, rates, trajectory, label, initial, catalogue, *, assemble=motion, audit=None):
    lines = [row.split() for row in catalogue.splitlines()[1:]]
    owners = [row[1] for row in lines]
    require(len(owners) == 512 and owners == sorted(set(owners)), "catalogue owners")
    lookup = {owner: i for i, owner in enumerate(owners)}
    velocity = np.array([list(map(float, r[8:11])) for r in lines])
    boost = np.array(BOOSTS[int(label[-1])])
    sites = velocity + boost
    origin = initial
    p, v, state, mesh = geometry(native, 0, owners, lookup, velocity, boost, assemble=assemble)
    for index, (first, last, dt, start, predicted) in enumerate(trajectory, 1):
        times = find(native, b"EVENT_STEP ")
        require(list(map(int, times[6:8])) == [first, last] and values(times[14:15])[0] == dt,
                "same accepted interval")
        incoming = moved(origin, dt, start[0])
        f0 = read_stage(rates, owners, index, "OLD", (first, last), dt, origin)
        old = (check_stage(p, v, state, origin[:3], mesh, sites, f0[:, 21:24]) if audit is None else
               audit(owners, index, "OLD", (first, last), dt, mesh, state, f0, (v, p, origin[:3], boost)))
        p, v, state, mesh = geometry(native, index, owners, lookup, velocity, boost, assemble=assemble)
        star = prediction(predictors, owners, index, first, last)
        f1 = read_stage(rates, owners, index, "STAR", (first, last), dt, incoming)
        new = (check_stage(p, v, star, incoming[:3], mesh, sites, f1[:, 21:24]) if audit is None else
               audit(owners, index, "STAR", (first, last), dt, mesh, star, f1, (v, p, incoming[:3], boost)))
        yield dict(first=first, last=last, old=old, star=new)
        origin = moved(origin, dt, [.5*(x+y) for x, y in zip(start[0], predicted[0])])
    for stream, name in [(predictors, "PREDICTORS"), (rates, "GAUGE")]:
        require(stream.readline() == f"{name}_END {len(trajectory)} {TICKS}\n".encode() and not stream.read(1),
                "complete stage streams")


def inputs(directory, label):
    pins = json.loads((ARCHIVE/"verification.json").read_bytes())
    summary = (ARCHIVE/(label+".json.gz")).read_bytes()
    require(sha(summary) == pins["files"][label+".json.gz"], "rate record")
    rate_report = json.loads(gzip.decompress(summary))
    history = json.loads(gzip.decompress((ORIGINS/(label+".json.gz")).read_bytes()))[-1]
    bodies = gzip.decompress((ORIGINS/(label+".bin.gz")).read_bytes())
    check_frame(rate_report, label, history, bodies)
    case = rate_report["case"]
    _, initial = checkpoint(bodies[-2*SIZE:-SIZE], label, 39, case["parent"])
    original = (directory/"catalog.txt").read_bytes()
    require(sha(original) == case["catalog"] and sha((directory/"gauge.txt").read_bytes()) == rate_report["gauge"],
            "physical inputs")
    return sha(summary), rate_report, history["rows"], initial, original


def run(directory, label, output):
    reference, report, trajectory, initial, original = inputs(directory, label)
    require(compare(directory, report["case"], BINARY) == report["hashes"], "different native input")
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred, \
            (directory/"gauge.txt").open("rb") as rates:
        stream = pairs(native, pred, rates, trajectory, label, initial, original)
        if output is None:
            print("FIRST_PAIR", label, next(stream))
            return
        rows = list(stream)
    report = dict(schema="m2c-b01-donor-v3", label=label, window=40, job=os.environ.get("SLURM_JOB_ID"),
                  reference=reference, rows=rows)
    with output.open("xb") as f:
        f.write(gzip.compress(json.dumps(report, sort_keys=True, allow_nan=False).encode(), mtime=0))
    print("ALL_PAIRS", label, len(rows), max(row[k]["transport"] for row in rows for k in ("old", "star")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("label")
    cli.add_argument("--output", type=Path, help="omit for the first-pair smoke test")
    run(**vars(cli.parse_args()))
