#!/usr/bin/env python3
"""Replay all 256 archived work deficits, or reduce the original three streams per history."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

from transport import LIMIT, PARTS, evaluate, require

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"entropy"
sys.path[:0] = [str(OLD), str(HERE.parent/"torque")]
import streams
import verify

PREVIOUS = "71b6cc9d0e016b2b7b3c4e3fe3ca3fe3ff1162ab9400c668305f55f91c5dbff2"
CONTROL = "ac800dea6af788f65c4166f4bb700ca9fbb4292f9e3914c0876f0d88139e85f6"
FIELDS = ("kinetic", "face", "centered", "deficit", *PARTS, "gradient_error", "residual")


def reduce(directory, key, old):
    case = streams.read(directory, key, evaluate)
    require(all(case[k] == old[k] for k in ("workflow", "sha256", "work_sha256", "stdout_sha256")),
            "native input identity")
    return [[row[k] for k in FIELDS] for row in case["steps"]]


def summarize(values, old):
    require(len(values) == len(old["steps"]) == 32, "step count")
    rows = []
    for numbers, previous in zip(values, old["steps"]):
        require(len(numbers) == len(FIELDS) and all(map(math.isfinite, numbers)), "step columns")
        row = dict(zip(FIELDS, numbers))
        require(abs(row["kinetic"]-row["face"]-row["deficit"]) < LIMIT
                and abs(row["centered"]-row["face"]-row["transfer"]) < LIMIT
                and abs(row["deficit"]+previous["thermal_kick"]) < LIMIT
                and abs(row["deficit"]-math.fsum(row[k] for k in PARTS)) == row["residual"]
                and 0 <= row["gradient_error"] < LIMIT and row["residual"] < LIMIT, "work mismatch")
        rows.append(row)
    totals = {k: math.fsum(r[k] for r in rows) for k in FIELDS[:-2]}
    require(abs(totals["deficit"]+old["original"]["thermal_kick"]) < LIMIT, "cumulative heat")
    return dict(totals, max_gradient_error=max(r["gradient_error"] for r in rows),
                max_residual=max(r["residual"] for r in rows))


def review(directory=None):
    scripts = [HERE/"transport.py", HERE/"test_transport.py", HERE.parent.parent/"check_surface.py"]
    verify.control_packet(HERE/"transport-controls", CONTROL, {"cp28s": 4},
                          {p.name: sha256(p.read_bytes()).hexdigest() for p in scripts})
    old = streams.pinned(OLD/"results.json", PREVIOUS)["cases"]
    saved = None if directory else json.loads((HERE/"deficit.json").read_bytes())
    values, summary = {}, {}
    for key in streams.NAMES:
        values[key] = reduce(directory, key, old[key]) if directory else saved["values"][key]
        summary[key] = summarize(values[key], old[key])
    report = dict(controls=CONTROL, previous=PREVIOUS, columns=list(FIELDS), values=values, summary=summary)
    if saved is not None:
        require(report == saved, "archived totals")
        return summary
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native", type=Path, nargs="?")
    try:
        print(json.dumps(review(cli.parse_args().native), sort_keys=True, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        cli.exit(2, f"invalid force split: {error}\n")
