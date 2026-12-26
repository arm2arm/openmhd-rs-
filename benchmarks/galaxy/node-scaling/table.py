"""Rebuilds the tables of the second part of README.md from rows.tsv: `table.py scaling` or `table.py layouts`.

Needs only the standard library.
"""

import csv
import sys
from pathlib import Path

BEFORE, AFTER = "d281587c", "8816c067"
ROWS = list(csv.DictReader(open(Path(__file__).with_name("rows.tsv")), delimiter="\t"))
for revision in (BEFORE, AFTER):
    if len({row["digest"] for row in ROWS if row["revision"] == revision}) != 1:
        raise SystemExit(f"{revision}: the final states differ")


def processes(row):
    return int(row["nodes"]) * int(row["processes_per_node"])


def scaling():
    rows = sorted((r for r in ROWS if r["revision"] == AFTER and r["threads"] == "1"), key=processes)
    first = float(rows[0]["seconds_per_step"])
    for r in rows:
        step = float(r["seconds_per_step"])
        print(f"| {processes(r)} | {r['nodes']} | {step:.2f} | {first / step:.3g} |")


def layouts():
    times = {(r["revision"], r["nodes"], r["processes_per_node"], r["threads"]): float(r["seconds_per_step"]) for r in ROWS}
    for revision, *layout in times:
        if revision == AFTER and (BEFORE, *layout) in times:
            print(f"| {' | '.join(layout)} | {times[(BEFORE, *layout)]:.2f} | {times[(AFTER, *layout)]:.2f} |")


if __name__ == "__main__":
    {"scaling": scaling, "layouts": layouts}[sys.argv[1]]()
