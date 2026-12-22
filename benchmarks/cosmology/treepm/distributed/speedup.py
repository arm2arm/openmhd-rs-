#!/usr/bin/env python3
"""Tabulate treepm-box logs: speedup.py [--old SECONDS WORKERS] LOG...

A log holds one or more runs, each headed `== NAME [HASH]`. The first run is
the reference for the relative speed unless --old gives a baseline.
"""

import argparse
import re

FIELD = re.compile(r"(\w+)=(\[[^]]*\]|\S+)")


def runs(lines):
    run = None
    for line in lines:
        if line.startswith("== "):
            run = {"name": line.split()[1], "hash": (line.split() + ["-"])[2]}
            yield run
        elif run is not None and line.startswith(("START ", "STEP ", "END ")):
            run.setdefault(line.split()[0], []).append(dict(FIELD.findall(line)))


def row(run):
    end, last = run["END"][-1], run["STEP"][-1]
    # A wait is the time an average rank idles for the slowest one.
    walk, wait = (float(last[key].split("/")[1]) for key in ("walk_s", "wait_s"))
    return {
        "name": run["name"], "hash": run["hash"][:8], "ranks": int(run["START"][0]["ranks"]),
        "steps": int(end["steps"]), "wall": float(end["wall_s"]), "step": float(last["wall_s"]),
        "wait": wait / (walk + wait), "peak": float(last["peak_mib"].split("/")[0]),
    }


def table(rows, old=None):
    base = old[0] if old else rows[0]["wall"]
    lines = ["| Run | Ranks | Steps | Whole run | Last step | Speed | Waiting | Peak per rank | Bits |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    if old:
        lines.append(f"| earlier solver | {old[1]} workers | | {base:.1f} s | | 1.0× | | | |")
    for r in rows:
        lines.append(f"| {r['name']} | {r['ranks']} | {r['steps']} | {r['wall']:.1f} s | {r['step']:.2f} s "
                     f"| {base / r['wall']:.1f}× | {r['wait']:.0%} | {r['peak']:.0f} MiB | {r['hash']} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", nargs=2, metavar=("SECONDS", "WORKERS"))
    parser.add_argument("logs", nargs="+")
    args = parser.parse_args()
    found = []
    for path in args.logs:
        with open(path, encoding="utf-8") as lines:
            found += [run for run in runs(lines)]
    unfinished = [run["name"] for run in found if "END" not in run or "STEP" not in run]
    done = [row(run) for run in found if run["name"] not in unfinished]
    if done:
        print(table(done, args.old and (float(args.old[0]), int(args.old[1]))))
    if unfinished:
        raise SystemExit("unfinished: " + ", ".join(unfinished))


if __name__ == "__main__":
    main()
