"""Inspect a known-axis diagnostic on the N = 16 inclined tube."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"face-replay"))
from measure import inspect, require, sha

ORIGINAL = "a65996d24a9bd26cc80fd04a442724e6edd8884439b6e6bbc1a2819506087339"
PARTS = ("transverse", "projected")
METRICS = ("energy", "axial")


def previous(data):
    require(sha(data) == ORIGINAL, "wrong magnetic trace report")
    return json.loads(data)


def compare(states, printed):
    require(set(states) == {"drift", "jump", *PARTS} and
            all(r["t"] == 1/16 for r in states.values()), "inconsistent endpoints")
    table = {}
    for key in METRICS:
        x = {name: row[key] for name, row in states.items()}
        y = printed[key]["estimate"]
        lo, hi = printed[key]["printed_interval"]
        require(lo <= y <= hi and all(math.isfinite(a) for a in x.values()), "invalid sample")
        err = {name: abs(value-y) for name, value in x.items()}
        table[key] = dict(
            estimate=y, printed_interval=[lo, hi], absolute_gap=err,
            inside=[k for k in x if lo <= x[k] <= hi],
            improved=[k for k in x if err[k] < err["drift"]],
            transverse_only=x["transverse"]-x["drift"],
            projected_only=x["projected"]-x["drift"],
            interaction=math.fsum([x["jump"], -x["transverse"], -x["projected"], x["drift"]]))
    table["improved_both"] = [p for p in PARTS if all(p in table[k]["improved"] for k in METRICS)]
    return table


def resolve(root):
    prior = previous((HERE.parent/"short-16.json").read_bytes())
    frames = {name: prior["frames"][name] for name in ("drift", "jump")}
    checks = {}
    for part in PARTS:
        trial, reference, shadow, _, _ = inspect(root, "short-16", part)
        require(reference == frames["drift"], "changed Drift trajectory")
        frames[part] = shadow
        checks[part] = trial
    openings = {r["first"]["faces"] for r in [*checks.values(), prior["runs"]["jump"]]}
    require(len(openings) == 3, "repeated intervention")
    comparison = compare({k: v[-1] for k, v in frames.items()}, prior["comparison"])
    return dict(case="short-16", comparison=comparison, frames=frames, runs=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(resolve(parser.parse_args().root), indent=2, allow_nan=False, sort_keys=True))
