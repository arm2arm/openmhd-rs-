#!/usr/bin/env python3
"""Print the comparison table of an M3 page from its results.tsv.

usage: pairs.py OLD NEW [--job JOB] [--memory-change] [--no-change]

OLD and NEW are entries of the column `revision` or `program`. Only runs of the
same job are compared. Both must have the same state hash, or the script fails.
"""

import argparse
import csv
from pathlib import Path

NAMES = {"sampled": "Deforming", "fixed": "Fixed"}


def percent(old, new):
    change = round(100 * (new / old - 1))
    return f"{'−' if change < 0 else '+' if change else ''}{abs(change)}%"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--job")
    parser.add_argument("--memory-change", action="store_true")
    parser.add_argument("--no-change", action="store_true")
    options = parser.parse_args()
    with Path("results.tsv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    pairs = {}
    for row in rows:
        if options.job in (None, row.get("job")):
            pairs.setdefault((row["mesh"], int(row["nodes"]), row.get("job")), {})[row.get("revision") or row["program"]] = row
    count = 0
    for (mesh, nodes, _), found in sorted(pairs.items(), key=lambda pair: (pair[0][0] == "fixed", pair[0][1:])):
        if options.old not in found or options.new not in found:
            continue
        count += 1
        old, new = found[options.old], found[options.new]
        if old["state_sha256"] != new["state_sha256"]:
            raise SystemExit(f"{mesh} on {nodes} nodes: the states differ")
        time, memory = ([float(row[key]) for row in (old, new)] for key in ("seconds", "largest_rss_gb"))
        cells = [NAMES[mesh], str(nodes), f"{time[0]:.1f} → {time[1]:.1f} s"]
        if not options.no_change:
            cells.append(percent(*time))
        cells.append(f"{memory[0]:.1f} → {memory[1]:.1f} GB")
        if options.memory_change:
            cells.append(percent(*memory))
        print("| " + " | ".join(cells) + " |")
    if not count:
        raise SystemExit("no pair of these two programs")


if __name__ == "__main__":
    main()
