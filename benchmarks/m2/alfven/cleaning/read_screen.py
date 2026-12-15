"""Audit screened induction on one W40 recorder replay."""
import argparse
import gzip
import json
import os
from pathlib import Path
import struct

import numpy as np

from origin import TICKS
from read_donor import inputs, pairs
from replay import compare, require, sha
from review import values
from screen import assemble, verify

BINARY = "38ff541af3ba65587dd3d7b907658655b1a2fb8f7a2d18af6b2c362931816c06"
JOBS = {"standing-1": "3279", "travelling-1": "3280", "standing-2": "3281",
        "travelling-2": "3282", "standing-0": "3283", "travelling-0": "3284"}


def read_source(stream, owners, index, name, ticks, dt):
    first, last = ticks
    row = stream.readline().split()
    require(len(row) == 7 and row[:6] ==
            f"SCREEN {index} {name} {first} {last} {len(owners)}".encode().split()
            and struct.pack(">d", values(row[6:])[0]) == struct.pack(">d", dt), "source clock")
    data = np.empty((len(owners), 9))
    for k, owner in enumerate(owners):
        entry = stream.readline().split()
        require(len(entry) == 11 and entry[:2] == [b"S", owner], "source owner or width")
        data[k] = values(entry[2:])
    require(np.isfinite(data).all(), "source not finite")
    return data


def run(directory, label, output):
    reference, report, trajectory, initial, original = inputs(directory, label)
    hashes = compare(directory, report["case"], BINARY)
    receipt = json.loads((directory/"receipt.json").read_bytes())
    require(receipt["matched"] is True and receipt["name"] == label and receipt["job"] == JOBS[label]
            and receipt["hashes"] == hashes and all(hashes[k] == report["hashes"][k]
            for k in ("predictors", "comparison_native", "comparison_checkpoint")), "replay identity")
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred, \
            (directory/"gauge.txt").open("rb") as rates, (directory/"screen.txt").open("rb") as sources:
        def audit(owners, index, name, ticks, dt, mesh, state, observed):
            source = read_source(sources, owners, index, name, ticks, dt)
            return verify(mesh, state, observed, source, dt, name)

        stream = pairs(native, pred, rates, trajectory, label, initial, original, assemble=assemble, audit=audit)
        if output is None:
            print("FIRST_PAIR", label, next(stream))
            return
        rows = list(stream)
        require(sources.readline() == f"SCREEN_END {len(trajectory)} {TICKS}\n".encode() and not sources.read(1),
                "complete screen stream")
    record = dict(schema="m2c-b01-screen-v1", label=label, window=40, job=os.environ.get("SLURM_JOB_ID"),
                  recorder=receipt["job"], hashes=hashes, reference=reference, gauge=report["gauge"],
                  screen=sha((directory/"screen.txt").read_bytes()), rows=rows)
    with output.open("xb") as f:
        f.write(gzip.compress(json.dumps(record, sort_keys=True, allow_nan=False).encode(), mtime=0))
    print("ALL_PAIRS", label, len(rows), max(row[k]["normal"] for row in rows for k in ("old", "star")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("label")
    cli.add_argument("--output", type=Path, help="omit for the first-pair smoke test")
    run(**vars(cli.parse_args()))
