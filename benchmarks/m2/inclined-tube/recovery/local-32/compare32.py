"""Measure the short N=32 Local transfer against both archived controls."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from analyze import archived, audit, inspect, require, sha

PREVIOUS = "f6161655b48d64cc60b0b5be12e4125841e80568367154f3eef5a421bdf007c5"
CONTROL = "ecfd1e5c5b8491210fd1c565d73019a8733b3104eef2f2c9ffb24cc3a0a65b4a"
BASE = ("drift", "jump")
TREATMENTS = (*BASE, "local")
METRICS = ("energy", "axial")


def prior(path, digest):
    data = path.read_bytes()
    require(sha(data) == digest, "changed comparison archive")
    return json.loads(data)


def compare(states, printed):
    require(set(states) == set(TREATMENTS) and all(v["t"] == 1/16 for v in states.values()),
            "inconsistent endpoints")
    table = {}
    for key in METRICS:
        x = {name: v[key] for name, v in states.items()}
        lo, y, hi = (printed[key][k] for k in ("lower", "estimate", "upper"))
        require(0 < lo <= y <= hi and all(0 <= a < math.inf for a in x.values()), "invalid sample")
        err = {name: abs(value-y) for name, value in x.items()}
        table[key] = dict(estimate=y, printed_interval=[lo, hi], absolute_gap=err,
                          inside=[k for k in x if lo <= x[k] <= hi],
                          by_gap=sorted(err, key=err.get))
    tr = {name: v["translation"] for name, v in states.items()}
    require(all(0 < a < math.inf for a in tr.values()), "translation reference")
    for name in BASE:
        delta = {k: table[k]["absolute_gap"]["local"] - table[k]["absolute_gap"][name]
                 for k in METRICS}
        table["versus_"+name] = dict(gap_change=delta, both=all(z < 0 for z in delta.values()),
                                      translation_change=tr["local"]-tr[name],
                                      translation_ratio=tr["local"]/tr[name])
    table["by_translation"] = sorted(tr, key=tr.get)
    return table


def analyze(root):
    key = "short-32"
    old = prior(HERE.parent.parent/"magnetic-traces"/"short-32.json", CONTROL)
    coarse = prior(HERE.parent/"report.json", PREVIOUS)
    data = archived("weights/report.json")["groups"]
    baseline = data[key]["reference"]
    trial, reference, shadow, _, _ = inspect(root, key, "local")
    require(reference == old["frames"]["drift"], "changed Drift trajectory")
    digest, recovery = audit(root/"short-32-local", baseline["initial_b2"], shadow, 32)
    trial["files"]["recovery.txt.xz"] = digest
    frames = dict(drift=reference, jump=old["frames"]["jump"], local=shadow)
    comparison = {}
    for n, rows in ((16, coarse["frames"]), (32, frames)):
        printed = data[f"short-{n}"]["reference"]["frames"][-1]
        require(printed["t"] == 1/16, "changed comparison time")
        comparison[str(n)] = compare({k: rows[k][-1] for k in TREATMENTS}, printed["published"])
    return dict(case=key, frames=frames, comparison=comparison, run=trial, recovery=recovery)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(analyze(parser.parse_args().root), indent=2, allow_nan=False, sort_keys=True))
