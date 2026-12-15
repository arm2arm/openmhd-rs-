"""Join the signed gauge rates to W40 raw snapshots, clocks and S9 histories."""
import argparse
import gzip
import json
from pathlib import Path
import struct

import numpy as np

from advective import CONTROLS, LIMIT, stage, update
from origin import TICKS, audit, checkpoint, means, shift
from origin_archive import SIZE
from replay import compare, require, sha
from review import N, find, prediction, snapshot, values

BASE = Path(__file__).resolve().parents[4]/"tests/reference/m2c_oblique_wave"
ORIGINS = BASE/"b01-origins-w40-20261215"
SCALAR = BASE/"b01-cleaning-w40-20261215"/"40"


def read_stage(stream, owners, index, name, ticks, dt, origin):
    first, last = ticks
    row = stream.readline().split()
    require(len(row) == 13 and row[:6] ==
            f"GAUGE {index} {name} {first} {last} {len(owners)}".encode().split(), "stage clock")
    require(tuple(map(int, row[6:9])) == tuple(origin[3:])
            and struct.pack("<4d", *values(row[9:])) == struct.pack("<4d", dt, *origin[:3]),
            "stage origin or step")
    data = np.empty((len(owners), 30))
    for k, owner in enumerate(owners):
        entry = stream.readline().split()
        require(len(entry) == 32 and entry[:2] == [b"G", owner], "rate owner or width")
        data[k] = values(entry[2:])
    return data


def moved(origin, dt, bulk):
    components = [shift(origin[k], origin[k+3], dt*bulk[k]) for k in range(3)]
    p, turns = zip(*components)
    return p + turns


def check_streams(native, predictors, rates, label, history, start, end):
    native.readline()
    native.readline()
    ids, points, volume, old, _, time = snapshot(native, 0)
    require(len(ids) == N and time == start[0], "W40 start")
    origin = start[1]
    count = len(history)
    for index, (first, last, dt, a, b) in enumerate(history, 1):
        times = find(native, b"EVENT_STEP ")
        require(len(times) == 16 and list(map(int, times[3:8])) == [count, 20, TICKS, first, last]
                and values(times[12:16])[::2] == (time, dt), "native interval")
        ids_after, sites, volumes, accepted, _, time = snapshot(native, index, find(native, b"SNAPSHOT "))
        require(ids_after == ids and time == values(times[13:14])[0], "endpoint owners and time")
        predicted = prediction(predictors, ids, index, first, last)
        require(a == means(volume.tolist(), old.tolist()) and b == means(volumes.tolist(), predicted.tolist()),
                "S9 gas means")
        predictor_origin = moved(origin, dt, a[0])
        ticks = first, last
        opening = stage(label, points, volume, old, origin[:3],
                        read_stage(rates, ids, index, "OLD", ticks, dt, origin))
        second = stage(label, sites, volumes, predicted, predictor_origin[:3],
                       read_stage(rates, ids, index, "STAR", ticks, dt, predictor_origin))
        corrected = update(dt, old, predicted, accepted, opening, second)
        yield dict(first=first, last=last, old=opening[0], star=second[0], **corrected)
        origin = moved(origin, dt, [.5*(x+y) for x, y in zip(a[0], b[0])])
        points, volume, old = sites, volumes, accepted
    require(time == end[0] and origin == end[1], "W40 terminal position")
    for stream, name in [(predictors, "PREDICTORS"), (rates, "GAUGE")]:
        require(stream.readline() == f"{name}_END {count} {TICKS}\n".encode() and not stream.read(1),
                "stage stream count or trailer")


def summarize(rows):
    stages = [row[k] for row in rows for k in ("old", "star")]
    maxima = {k: max(item[k] for item in stages) for k in stages[0]}
    maxima.update({k: max(row[k] for row in rows) for k in ("predictor", "corrector")})
    sensitive = {k: sum(stage[k] > LIMIT for stage in stages) for k in CONTROLS}
    return dict(intervals=len(rows), stages=len(stages), cells_per_stage=N, maxima=maxima,
                sensitive_stages=sensitive)


def run(directory, label, executable, output):
    case = json.loads((SCALAR/"cases.json").read_bytes())[label]
    original = json.loads(gzip.decompress((SCALAR/(label+"-svd.json.gz")).read_bytes()))
    name = label+".json.gz"
    pins = json.loads((ORIGINS/"verification.json").read_bytes())
    for f in (name, label+".bin.gz"):
        require(sha((ORIGINS/f).read_bytes()) == pins["files"][f], "S9 archive")
    stored = gzip.decompress((ORIGINS/(label+".bin.gz")).read_bytes())
    record = json.loads(gzip.decompress((ORIGINS/name).read_bytes()))[-1]
    require(record["case"] == case and record["label"] == label and record["window"] == 40
            and record["recorder"] == original["record"]["hashes"], "S9 and cleaning archive")
    start = checkpoint(stored[-2*SIZE:-SIZE], label, 39, case["parent"])
    end = checkpoint(stored[-SIZE:], label, 40, case["checkpoint"])
    ticks = [[r["first"], r["last"]] for r in original["intervals"]]
    require(len(ticks) == case["intervals"] and
            audit(start, end, record["rows"], record["clock"], ticks) == record["result"], "S9 replay")
    receipt = json.loads((directory/"receipt.json").read_bytes())
    hashes = compare(directory, case, sha(executable.read_bytes()))
    require(receipt["matched"] is True and receipt["name"] == label and hashes == receipt["hashes"]
            and sha((directory/"catalog.txt").read_bytes()) == case["catalog"]
            and hashes["comparison_native"] == case["native"]
            and hashes["comparison_checkpoint"] == case["checkpoint"]
            and hashes["predictors"] == record["recorder"]["predictors"], "registered trajectory")
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred, \
            (directory/"gauge.txt").open("rb") as rates:
        rows = list(check_streams(native, pred, rates, label, record["rows"], start, end))
    report = dict(schema="m2c-b01-advective-rates-v1", label=label, window=40,
                  case=case, job=receipt["job"], hashes=hashes, gauge=sha((directory/"gauge.txt").read_bytes()),
                  summary=summarize(rows), rows=rows)
    with output.open("xb") as stream:
        stream.write(gzip.compress(json.dumps(report, sort_keys=True, allow_nan=False).encode(), mtime=0))
    print(label, report["summary"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("label")
    cli.add_argument("executable", type=Path)
    cli.add_argument("output", type=Path)
    run(**vars(cli.parse_args()))
