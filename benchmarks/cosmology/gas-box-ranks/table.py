"""Rebuilds the tables of README.md from rows.tsv: `table.py scaling` or `table.py revisions`.

Needs only the standard library.
"""

import csv
import sys
from pathlib import Path

DIGEST = {
    "4c739a72": "2302c256", "554cc73a": "2302c256", "73ed52aa": "2302c256", "f2410a66": "2302c256",
    "88de6597": "0bc50600", "539b98c2": "70dfa41a", "6a5faafd": "c14f3a35",
    "e7befc3b": "22079945",
}
CHANGES = {
    "4c739a72": "Sorted state, timers",
    "554cc73a": "Program on the MPI thread",
    "f2410a66": "Search box across a periodic side",
    "88de6597": "Near pairs of a leaf together, one walk for force and potential",
    "539b98c2": "Fewer sources, faster transports",
    "6a5faafd": "Half of the modes, volume solver with sweeps, no sorting of mesh nodes",
    "e7befc3b": "Volume solver that cannot diverge",
}
FINAL = "e7befc3b"
# The energy integral in the header of this run differs, see README.md. Its matter does not.
CLOCK = "107c2e39"
ROWS = [row for row in csv.DictReader(open(Path(__file__).with_name("rows.tsv")), delimiter="\t")]
for row in ROWS:
    known = (DIGEST.get(row["revision"], ""), CLOCK)
    if not row["digest"].startswith(known):
        raise SystemExit(f"another state: {row}")


def processes(row):
    return int(row["nodes"]) * int(row["processes_per_node"])


def scaling():
    rows = [r for r in ROWS if r["revision"] == FINAL and r["node"] == "new" and r["threads"] == "1" and processes(r) <= 256]
    rows.sort(key=processes)
    first = rows[0]
    full = next(r for r in rows if processes(r) == 64)
    for r in rows:
        speed = float(first["seconds_per_step"]) / float(r["seconds_per_step"]) * processes(first)
        part = float(full["seconds_per_step"]) / float(r["seconds_per_step"]) * 64 / processes(r)
        print(f"| {processes(r)} | {r['nodes']} | {float(r['seconds_per_step']):.2f} | {speed:.1f} | {100 * speed / processes(r):.0f}% | "
              f"{100 * part:.0f}% | {float(r['gas']) / 5:.2f} | {float(r['gb_per_process']):.2f} |")


def revisions():
    for name, change in CHANGES.items():
        show = []
        for kind in ("old", "new"):
            times = {processes(r): float(r["seconds_per_step"]) for r in ROWS if r["revision"] == name and r["node"] == kind}
            show += [f"{times[n]:.1f}" if n in times else "–" for n in (48, 96)]
        print(f"| `{name}` | {change} | {' | '.join(show)} | `{DIGEST[name]}` |")


if __name__ == "__main__":
    {"scaling": scaling, "revisions": revisions}[sys.argv[1]]()
