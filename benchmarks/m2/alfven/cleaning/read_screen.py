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
from screen_limits import BINARY, JOBS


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


def run(directory, label, output, flux=False, moving=False):
    require(not (flux and moving), "one independent calculation per record")
    reference, report, trajectory, initial, original = inputs(directory, label)
    hashes = compare(directory, report["case"], BINARY)
    receipt = json.loads((directory/"receipt.json").read_bytes())
    require(receipt["matched"] is True and receipt["name"] == label and receipt["job"] == JOBS[label]
            and receipt["hashes"] == hashes and all(hashes[k] == report["hashes"][k]
            for k in ("predictors", "comparison_native", "comparison_checkpoint")), "replay identity")
    digest = sha((directory/"screen.txt").read_bytes())
    build = assemble
    if flux or moving:
        from screen_archive import DEFAULT
        name = label+".json.gz"
        raw = (DEFAULT/name).read_bytes()
        signed = json.loads(gzip.decompress(raw))
        require(sha(raw) == json.loads((DEFAULT/"verification.json").read_bytes())["files"][name]
                and signed["reference"] == reference and signed["hashes"] == hashes
                and signed["screen"] == digest and signed["recorder"] == JOBS[label], "changed screen input")
        if moving:
            import moving_rate
            from surface_rate import motion
            build = motion
        else:
            import physical_flux
            build = physical_flux.mesh
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred, \
            (directory/"gauge.txt").open("rb") as rates, (directory/"screen.txt").open("rb") as sources:
        def audit(owners, index, name, ticks, dt, mesh, state, observed, context):
            source = read_source(sources, owners, index, name, ticks, dt)
            if moving:
                return moving_rate.audit(context[1], mesh, state, source)
            if flux:
                volume, points, origin, boost = context
                return physical_flux.stage(mesh, volume, points, state, origin, observed, source, label, boost)
            return verify(mesh, state, observed, source, dt, name)

        stream = pairs(native, pred, rates, trajectory, label, initial, original, assemble=build, audit=audit)
        if output is None:
            print("FIRST_PAIR", label, next(stream))
            return
        rows = list(stream)
        require(sources.readline() == f"SCREEN_END {len(trajectory)} {TICKS}\n".encode() and not sources.read(1),
                "complete screen stream")
    kind, key = ("moving", "rate") if moving else (("flux", "target") if flux else ("screen", "normal"))
    schema = f"m2c-b01-{kind}-v1"
    record = dict(schema=schema, label=label, window=40, job=os.environ.get("SLURM_JOB_ID"),
                  recorder=receipt["job"], hashes=hashes, reference=reference, gauge=report["gauge"],
                  screen=digest, rows=rows)
    with output.open("xb") as f:
        f.write(gzip.compress(json.dumps(record, sort_keys=True, allow_nan=False).encode(), mtime=0))
    print("ALL_PAIRS", label, len(rows), max(row[k][key] for row in rows for k in ("old", "star")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("label")
    cli.add_argument("--moving", action="store_true", help="differentiate via the boundary integral")
    cli.add_argument("--flux", action="store_true", help="use the independent physical face solver")
    cli.add_argument("--output", type=Path, help="omit for the first-pair smoke test")
    run(**vars(cli.parse_args()))
