"""One serial asymmetric control. Use the same registered driver wrapper."""

import csv
import hashlib
import json
import lzma
from pathlib import Path
import runpy
import sys


def audit(case):
    table = Path("ordering.tsv")
    with table.open() as stream:
        rows = [
            {k: (int(v) if k in ("id", "rank") else float(v)) for k, v in row.items()}
            for row in csv.DictReader(stream, delimiter="\t")
        ]
    if rows != sorted(rows, key=lambda row: (row["total"], row["id"])):
        raise ValueError("unsorted aperture")
    moved = next(row for row in rows if row["id"] == 4097)
    winner, runner = rows[:2]
    gap = runner["total"] - winner["total"]
    packed = lzma.compress(table.read_bytes(), preset=4)
    Path("ordering.tsv.xz").write_bytes(packed)
    print("GAP", json.dumps({
        "case": case,
        "samples": len(rows),
        "displaced_dark": moved,
        "first_five": rows[:5],
        "gap": gap,
        "gap_over_abs_winner": gap / abs(winner["total"]),
        "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
        "packed_sha256": hashlib.sha256(packed).hexdigest(),
    }, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    which, = sys.argv[1:]
    runpy.run_path("case.py", run_name="__main__")
    audit(which)
