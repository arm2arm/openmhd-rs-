"""Rebuilds the tables of README.md from rows.tsv: `table.py scaling` or `table.py layouts`.

Needs only the standard library.
"""

import csv
import sys
from pathlib import Path

REVISIONS = OLD, FIRST, SECOND = "91b1f896", "647e6af1", "78d5769c"
ROWS = list(csv.DictReader(open(Path(__file__).with_name("rows.tsv")), delimiter="\t"))
for revision in REVISIONS:
    if len({row["digest"] for row in ROWS if row["revision"] == revision}) != 1:
        raise SystemExit(f"{revision}: the final states differ")
if len({(row["mass"], row["dust"]) for row in ROWS}) != 1:
    raise SystemExit("the masses differ")


def processes(row):
    return int(row["nodes"]) * int(row["processes_per_node"])


def scaling():
    rows = sorted((r for r in ROWS if r["revision"] == SECOND and r["threads"] == "1"), key=processes)
    first = float(rows[0]["seconds_per_step"])
    for r in rows:
        step = float(r["seconds_per_step"])
        print(f"| {processes(r)} | {r['nodes']} | {step:.2f} | {first / step:.3g} |")


def layouts():
    """Layouts that use at least 48 cores of each node."""
    times = {}
    for r in ROWS:
        if int(r["processes_per_node"]) * int(r["threads"]) >= 48:
            layout = int(r["nodes"]), int(r["processes_per_node"]), int(r["threads"])
            times.setdefault(layout, {})[r["revision"]] = float(r["seconds_per_step"])
    for layout, found in sorted(times.items()):
        show = [f"{found[v]:.2f}" if v in found else "–" for v in REVISIONS]
        print(f"| {' | '.join(map(str, layout))} | {' | '.join(show)} |")


if __name__ == "__main__":
    {"scaling": scaling, "layouts": layouts}[sys.argv[1]]()
