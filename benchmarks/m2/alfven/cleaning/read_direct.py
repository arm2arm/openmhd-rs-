"""Reconstruct conditional W40 magnetic updates without using recorded source terms."""
import argparse
import gzip
import json
import math
import os
from pathlib import Path

import numpy as np

from advective import GUIDE, error
from check_advective import moved, ORIGINS
from direct import measure, Operators, step
from origin import BOOSTS, checkpoint, means, TICKS
from origin_archive import SIZE
from read_donor import geometry, inputs
from replay import compare, require, sha
from review import find, prediction, values
from scalar import FIELD, POTENTIAL
from screen_archive import DEFAULT
from screen_limits import ABSOLUTE, BINARY, JOBS


def intervals(native, predictors, label, rows, opening, terminal, catalogue, *, gas=False):
    lines = [row.split() for row in catalogue.splitlines()[1:]]
    ids = [row[1] for row in lines]
    require(len(ids) == 512 and ids == sorted(set(ids)), "catalogue owners")
    lookup = {owner: index for index, owner in enumerate(ids)}
    velocity = np.array([list(map(float, r[8:11])) for r in lines])
    boost = np.array(BOOSTS[int(label[-1])])
    reference = boost+(GUIDE if label.startswith("standing-") else 0.)

    def snapshot(index):
        return geometry(native, index, ids, lookup, velocity, boost, assemble=Operators.build)

    points, volume, old, mesh = snapshot(0)
    time, origin = opening
    tick = 0
    for i, (first, last, dt, start, predicted) in enumerate(rows, 1):
        times = find(native, b"EVENT_STEP ")
        require(len(times) == 16 and list(map(int, times[3:8])) == [len(rows), 20, TICKS, first, last]
                and first == tick < last <= TICKS and values(times[12:16])[::2] == (time, dt),
                "accepted interval")
        after, volumes, accepted, endpoint = snapshot(i)
        left = means(volume.tolist(), old[:, :5].tolist())
        require(left == start, "opening velocity means")
        incoming = moved(origin, dt, left[0])
        base = (mesh, points, old[:, :9].copy(), origin[:3])
        next_mesh = (endpoint, after, incoming[:3])
        if gas:
            from gas_replay import coupled, compare_gas
            magnetic, states = coupled(dt, base, next_mesh, reference)
        star = prediction(predictors, ids, i, first, last)
        right = means(volumes.tolist(), star[:, :5].tolist())
        require(right == predicted, "predicted velocity means")
        extra = {}
        if gas:
            extra["gas"] = [compare_gas(volumes, trial, checked)
                            for trial, checked in zip(states, (star, accepted), strict=True)]
        else:
            magnetic = step(dt, base, next_mesh, star[:, :5].copy(), reference)
        field, forecast, corrected, raw, z1, a, b = magnetic
        target = accepted[:, POTENTIAL]
        yield dict(first=first, last=last, old=a, star=b, **extra,
                   field=error(field-old[:, FIELD], "opening field", ABSOLUTE),
                   predictor=measure(forecast, star), corrector=measure(corrected, accepted),
                   omitted=error(raw-target, "omitted", math.inf),
                   doubled=error(corrected[0]+z1-target, "doubled", math.inf))
        tick = last
        time = values(times[13:14])[0]
        origin = moved(origin, dt, [.5*(x+y) for x, y in zip(left[0], right[0])])
        points, volume, old, mesh = after, volumes, accepted, endpoint
    require((time, origin) == terminal and tick == TICKS, "terminal origin and clock")
    require(predictors.readline() == f"PREDICTORS_END {len(rows)} {tick}\n".encode() and not predictors.read(1),
            "complete predictors")


def run(directory, label, output, gas=False):
    # Check hashes and trajectory identity. Neither gauge.txt nor screen.txt
    # supplies a numerical input to intervals().
    reference, report, history, initial, catalogue = inputs(directory, label)
    case = report["case"]
    name = label + ".json.gz"
    archived = (DEFAULT/name).read_bytes()
    signed = json.loads(gzip.decompress(archived))
    hashes = compare(directory, case, BINARY)
    receipt = json.loads((directory/"receipt.json").read_bytes())
    require(sha(archived) == json.loads((DEFAULT/"verification.json").read_bytes())["files"][name]
            and signed["reference"] == reference and signed["hashes"] == hashes == receipt["hashes"]
            and signed["recorder"] == JOBS[label] == receipt["job"] and receipt["matched"] is True
            and receipt["name"] == label and hashes["comparison_native"] == case["native"]
            and hashes["comparison_checkpoint"] == case["checkpoint"]
            and case["window"] == 40 and len(history) == case["intervals"], "physical input identity")
    bodies = gzip.decompress((ORIGINS/(label+".bin.gz")).read_bytes())
    opening = checkpoint(bodies[-2*SIZE:-SIZE], label, 39, case["parent"])
    terminal = checkpoint(bodies[-SIZE:], label, 40, case["checkpoint"])
    require(opening[1] == initial, "initial origin")
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred:
        stream = intervals(native, pred, label, history, opening, terminal, catalogue, gas=gas)
        if output is None:
            print("FIRST_PAIR", label, next(stream))
            return
        rows = list(stream)
    result = dict(schema="m2c-b01-coupled-v1" if gas else "m2c-b01-direct-v1", label=label, window=40,
                  job=os.environ.get("SLURM_JOB_ID"), recorder=JOBS[label],
                  source=sha(archived), hashes=hashes, rows=rows)
    with output.open("xb") as f:
        f.write(gzip.compress(json.dumps(result, sort_keys=True, allow_nan=False).encode(), mtime=0))
    print("ALL_PAIRS", label, len(rows), max(row["corrector"]["potential"] for row in rows))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("label", choices=sorted(JOBS))
    cli.add_argument("--gas", action="store_true", help="reconstruct both gas updates from the opening data")
    cli.add_argument("--output", type=Path, help="omit for the first stage pair")
    run(**vars(cli.parse_args()))
