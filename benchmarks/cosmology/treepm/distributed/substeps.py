#!/usr/bin/env python3
"""Compare the two programs of the substep balance: substeps.py DIRECTORY

Means of the steps after the first. The seconds in the logs count from the
start of the run, and `largest/mean` is over the ranks.
"""

import sys
from pathlib import Path

from speedup import runs


def measure(path):
    (run,) = runs(path.read_text(encoding="utf-8").splitlines())
    if len(run.get("END", [])) != 1:
        raise SystemExit(f"unfinished: {path}")
    first, *rest = run["STEP"]
    mean = lambda row, key: float(row[key].split("/")[1])
    return {
        "hash": run["hash"], "ranks": int(run["START"][0]["ranks"]),
        "step": sum(float(row["wall_s"]) for row in rest) / len(rest),
        "wait": (mean(rest[-1], "wait_s") - mean(first, "wait_s")) / len(rest),
        "decompose": (mean(rest[-1], "decompose_s") - mean(first, "decompose_s")) / len(rest),
        "peak": float(rest[-1]["peak_mib"].split("/")[0]),
    }


def main(folder):
    print("| Particles | Nodes | Step before | after | Speed | Wait before | after | Peak before | after | Final file |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    same = True
    order = lambda path: tuple(int(part) for part in path.stem.removeprefix("new-pm").split("-n"))
    for path in sorted(folder.glob("new-*.log"), key=order):
        side, nodes = order(path)
        new, old = measure(path), measure(path.with_name(path.name.replace("new-", "old-")))
        equal = new["hash"] == old["hash"] and new["ranks"] == old["ranks"]
        same &= equal
        print(f"| {side}³ | {nodes} | {old['step']:.1f} s | {new['step']:.1f} s | {old['step'] / new['step']:.2f}× "
              f"| {old['wait']:.1f} s | {new['wait']:.1f} s | {old['peak']:.0f} MiB | {new['peak']:.0f} MiB "
              f"| {'same' if equal else 'DIFFERENT'} |")
    return not same


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
