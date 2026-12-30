"""Run one original serial case and reduce its pre-source aperture table."""

import csv
import hashlib
import json
import lzma
import math
from pathlib import Path
import runpy
import sys

A, B = 1538, 586
SITES = {
    A: [7.031327508609433, 0.7812202231412599, 19.53126985123916],
    B: [32.03132750860943, 13.281220223141261, 7.031269851239158],
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def audit(case):
    table = Path("ordering.tsv")
    with table.open() as stream:
        rows = [
            {k: (int(v) if k in ("id", "rank") else float(v)) for k, v in row.items()}
            for row in csv.DictReader(stream, delimiter="\t")
        ]
    by_id = {row["id"]: row for row in rows}
    require(len(by_id) == len(rows), "unique catalogue IDs")
    require(rows == sorted(rows, key=lambda row: (row["total"], row["id"])), "order")
    chosen = {"shared1": A, "mixed1": B}[case]
    require(rows[0]["id"] == chosen, "original winning ID")
    for i, site in SITES.items():
        require([by_id[i][k] for k in "xyz"] == site, "candidate position")
    phi = rows[0]["total"]
    gap = rows[1]["total"] - phi
    signed = {k: by_id[B][k] - by_id[A][k] for k in ("pm", "short", "total")}
    phase = [row for row in rows if row["id"] < 4096 and row["id"] % 4 == 2]
    packed = lzma.compress(table.read_bytes(), preset=4)
    Path("ordering.tsv.xz").write_bytes(packed)
    summary = {
        "case": case,
        "samples": len(rows),
        "first_five": rows[:5],
        "site_A": by_id[A],
        "site_B": by_id[B],
        "B_minus_A": signed,
        "gap": gap,
        "gap_in_winner_ulps": gap / math.ulp(phi),
        "gap_over_abs_winner": gap / abs(phi),
        "site_separation": math.dist(SITES[A], SITES[B]),
        "ties_at_minimum": sum(row["total"] == phi for row in rows),
        "same_phase_gas_count": len(phase),
        "same_phase_spread": max(row["total"] for row in phase) - phi,
        "other_phase_gap": min(row["total"] for row in rows
                               if row["id"] >= 4096 or row["id"] % 4 != 2) - phi,
        "table_sha256": hashlib.sha256(table.read_bytes()).hexdigest(),
        "packed_sha256": hashlib.sha256(packed).hexdigest(),
    }
    print("GAP", json.dumps(summary, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    which, = sys.argv[1:]
    runpy.run_path("case.py", run_name="__main__")
    audit(which)
