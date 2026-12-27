#!/usr/bin/env python3
"""Verify the gas-only collision archive and compare its final L1 errors."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import zlib

import balance
import front


SIDES = (64, 128, 256)
RATES = (16, 32)
FIELDS = ("rho", "p", "q")


def key(n, rate):
    return f"collision-{n}-{rate}"


CASES = {key(n, rate): (n, rate) for n in SIDES for rate in RATES}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate manifest key")
    return data


def inventory(meta, archives):
    binary, jobs = meta["binaries"]["sheet-force"], meta["runs"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off"
            and meta["codegen_units"] == 16, "build identity")
    require(isinstance(jobs, dict) and {k for k in jobs if k.startswith("collision-")} == CASES.keys()
            and set(archives) == {k+".txt.gz" for k in CASES}, "collision inventory")
    return binary


def packet(packed, job, binary, n, rate, *, strain=False):
    require(n in SIDES and rate in RATES, "unregistered collision")
    name = key(n, rate)
    verb = "strain-collision" if strain else "collision"
    args = ["timeout", "1800", "./solver", verb, str(n), str(rate)]
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == args and job["inputs"] == {"solver": binary}
            and type(job["return_code"]) is int and job["return_code"] == 0
            and type(job["cpu"]) is int and type(job["threads"]) is int
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["compression"] == "gzip" and type(lfs) is int and lfs in (0, 1),
            "receipt "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "observed resources "+name)
    require(sha256(packed).hexdigest() == job["archived_sha256"], "archive digest "+name)
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"], "stdout digest "+name)
    require(raw.endswith(b"\n") and b"\r" not in raw, "native framing "+name)
    return raw.decode("ascii")


def case(text, n, rate):
    """Audit the ledger before using its frames for any profile measurements."""
    steps = n*rate
    summary, frames = balance.read(text, n, rate)
    require((summary["n"], summary["rate"], summary["steps"]) == (n, rate, steps)
            and summary["passed"] is True, "balance "+key(n, rate))
    profile = front.measure(n, steps, frames)
    errors = profile["l1"]
    require(errors.keys() == set(FIELDS)
            and all(type(v) in (float, int) and math.isfinite(v) and v >= 0. for v in errors.values()),
            "invalid L1 errors "+key(n, rate))
    return dict(n=n, rate=rate, steps=steps, balance=summary, front=profile)


def changes(cases, coarse, fine):
    """Take differences of error norms, distinct from norms of profile differences."""
    a, b = [cases[k]["front"]["l1"] for k in (coarse, fine)]
    signed = {k: b[k]-a[k] for k in FIELDS}
    return dict(coarse=coarse, fine=fine, signed=signed, absolute={k: abs(v) for k, v in signed.items()},
                l1_decreased={k: v < 0 for k, v in signed.items()})


def decreasing(rows):
    require(len(rows) >= 2, "need two changes to compare their magnitudes")
    return {k: all(b["absolute"][k] < a["absolute"][k] for a, b in zip(rows, rows[1:]))
            for k in FIELDS}


def diagnostics(cases):
    require(cases.keys() == CASES.keys(), "incomplete comparison")
    # At fixed rate the grid and the number of steps both double. At fixed
    # grid there is one clock difference, so no temporal order can be inferred.
    grid, clock, trend = {}, {}, {}
    for rate in RATES:
        pair = [changes(cases, key(a, rate), key(b, rate)) for a, b in zip(SIDES, SIDES[1:])]
        for item in pair:
            grid[item["fine"]] = item
        trend[str(rate)] = dict(l1_strictly_decreasing={
            k: all(item["l1_decreased"][k] for item in pair) for k in FIELDS},
            absolute_change_strictly_decreasing=decreasing(pair))
    for n in SIDES:
        item = changes(cases, key(n, RATES[0]), key(n, RATES[1]))
        clock[item["fine"]] = item
    return dict(grid_changes=grid, clock_changes=clock, grid_trends=trend,
                clock_change_strictly_decreasing_with_grid=decreasing(list(clock.values())))


def review(directory):
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = inventory(meta, (p.name for p in directory.glob("collision-*")))
    cases = {}
    for name, (n, rate) in CASES.items():
        job = meta["runs"][name]
        text = packet((directory/(name+".txt.gz")).read_bytes(), job, binary, n, rate)
        cases[name] = dict(case(text, n, rate), archived_sha256=job["archived_sha256"],
                           output_sha256=job["output_sha256"])
    return dict(binary=binary, revision=meta["revision"], cases=cases, **diagnostics(cases), passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    try:
        report = review(args.rows)
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error) as exc:
        parser.exit(1, f"invalid collision archive: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
