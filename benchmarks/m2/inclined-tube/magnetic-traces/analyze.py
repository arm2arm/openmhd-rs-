"""Audit one short 2 × 2 comparison against the archived Drift and Field runs."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"face-replay"))
from measure import archived, inspect, require, sha

PARTS = ("mean", "jump", "both")
KEYS = ("energy", "axial")
REPLAY = "eda25c93de62760b322eac39975a385da8ef377edcd11a59ae3d3b0dcee6f058"


def compare(rows, field, printed):
    require(set(rows) == {"drift", *PARTS} and set(printed) == set(KEYS),
            "incomplete comparison")
    require(all(row["t"] == 1/16 for row in [*rows.values(), field]), "wrong time")
    table = {}
    for key in KEYS:
        x = {name: row[key] for name, row in rows.items()}
        p = printed[key]
        lower, y, upper = [p[k] for k in ("lower", "estimate", "upper")]
        require(lower <= y <= upper and all(math.isfinite(a) for a in (*x.values(), field[key])),
                "invalid values")
        errors = {name: abs(value-y) for name, value in x.items()}
        table[key] = dict(
            printed_interval=[lower, upper], estimate=y,
            absolute_gap=errors,
            inside=[name for name, value in x.items() if lower <= value <= upper],
            improved=[name for name in PARTS if errors[name] < errors["drift"]],
            mean_only=x["mean"]-x["drift"], jump_only=x["jump"]-x["drift"],
            interaction=math.fsum([x["both"], -x["mean"], -x["jump"], x["drift"]]),
            both_minus_field=x["both"]-field[key])
    table["improved_both"] = [p for p in PARTS if all(p in table[k]["improved"] for k in KEYS)]
    return table


def analyze(root, case):
    old = (HERE.parent/"face-replay/report.json").read_bytes()
    require(sha(old) == REPLAY, "changed Field archive")
    previous = json.loads(old)["groups"][case]["frames"]
    published = archived("weights/report.json")["groups"][case]["reference"]["frames"][-1]
    require(published["t"] == 1/16, "printed epoch")
    frames, checks = {}, {}
    for part in PARTS:
        trial, reference, shadow, _, _ = inspect(root, case, part)
        require(frames.setdefault("drift", reference) == reference, "different Drift histories")
        # Vector norms can round differently across Python releases.
        require(len(reference) == len(previous["drift"]), "missing Drift frame")
        for r, old_r in zip(reference, previous["drift"]):
            require(all(r[k] == old_r[k] for k in ("t", *KEYS)), "different Drift values")
        frames[part] = shadow
        checks[part] = trial
    require(len({v["first"]["faces"] for v in checks.values()}) == 3,
            "reused intervention at opening")
    comparison = compare({k: v[-1] for k, v in frames.items()},
                         previous["field"][-1], published["published"])
    return dict(case=case, comparison=comparison, frames=frames, runs=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("case", choices=("short-16", "short-32"))
    args = parser.parse_args()
    print(json.dumps(analyze(args.root, args.case), indent=2, allow_nan=False, sort_keys=True))
