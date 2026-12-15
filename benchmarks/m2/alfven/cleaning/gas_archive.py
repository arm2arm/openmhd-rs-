"""Audit gas and magnetic predictions against identical clocks and independent face counts."""
import argparse
import gzip
import json
import math
from pathlib import Path

from advective_archive import LABELS, bound
from direct_archive import DEFAULT as DIRECT, check_frame, review as previous, summarize
from replay import require, sha


DEFAULT = DIRECT.parent/"b01-gas-w40-20261215"
REVIEWER = "cc563a8bd3321bca079a712285e1a00f651878bb"
JOBS = {"standing-1": "3882", "travelling-1": "3883", "standing-2": "3884",
        "travelling-2": "3885", "standing-0": "3886", "travelling-0": "3887"}
STAGES = ("predictor", "corrector")
CHANNELS = ("mass", "momentum_x", "momentum_y", "momentum_z", "energy")
LIMITS = dict(errors=5.e-14, closure=1.e-12, imbalance=2.e-12)
CONTROLS = ("omit_sweep", "hll")


def verify(record, source, label):
    rows = check_frame(record, source, source["source"], label, schema="m2c-b01-coupled-v1",
                       jobs=JOBS, extra=("gas",))
    for row in rows:
        gas = row["gas"]
        require(type(gas) is list and len(gas) == 2, "gas stages")
        for stage in gas:
            require(set(stage) == {*LIMITS, *CONTROLS} and type(stage["errors"]) is list
                    and len(stage["errors"]) == len(CHANNELS), "gas channels")
            for value in stage["errors"]:
                bound(value, LIMITS["errors"])
            for name in ("closure", "imbalance", *CONTROLS):
                bound(stage[name], LIMITS.get(name, math.inf))
    return rows


def summary(rows):
    results = {}
    for i, stage in enumerate(STAGES):
        checks = [r["gas"][i] for r in rows]
        peaks = {name: max(c["errors"][k] for c in checks) for k, name in enumerate(CHANNELS)}
        controls = {}
        for name in CONTROLS:
            errors = [c[name] for c in checks]
            detected = sum(e > LIMITS["errors"] for e in errors)
            controls[name] = dict(minimum=min(errors), maximum=max(errors), detected=detected,
                                  insensitive=len(rows)-detected)
        results[stage] = dict(maxima=peaks, controls=controls, closure=max(c["closure"] for c in checks),
                              imbalance=max(c["imbalance"] for c in checks))
    return dict(gas=results, **summarize(rows))


def review(root):
    original = previous(DIRECT)
    raw = (DIRECT/"verification.json").read_bytes()
    require(original == json.loads(raw), "incomplete direct reference")
    frames, files, rows = {}, {}, []
    for label in LABELS:
        name = label+".json.gz"
        parent = (DIRECT/name).read_bytes()
        require(sha(parent) == original["files"][name], "wrong direct packet")
        data = (root/name).read_bytes()
        files[name] = sha(data)
        current = verify(json.loads(gzip.decompress(data)), json.loads(gzip.decompress(parent)), label)
        frames[label] = summary(current)
        rows.extend(current)
    report = summary(rows)
    require(all(report[k] == original[k] for k in ("intervals", "stages", "cell_stages", "faces")),
            "different W40 population")
    return dict(schema="m2c-b01-coupled-archive-v1", reviewer=REVIEWER, jobs=JOBS, window=40,
                direct=sha(raw), full_period=False, limits=LIMITS, files=files, frames=frames, **report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=DEFAULT)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = review(args.root)
    path = args.root/"verification.json"
    if args.record:
        with path.open("x") as stream:
            json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
    require(result == json.loads(path.read_bytes()), "different coupled archive")
    print({k: result[k] for k in ("intervals", "stages", "cell_stages", "faces", "gas", "maxima")})
