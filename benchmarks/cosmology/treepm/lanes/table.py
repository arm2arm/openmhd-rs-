#!/usr/bin/env python3
"""Rebuild the timing table from summary.json."""

import json
from pathlib import Path

RUNS = json.loads(Path(__file__).with_name("summary.json").read_text(encoding="utf-8"))
for catalogue, title in (("lattice", "Lattice"), ("clusters", "Clustered")):
    for name in ("serial", "ordered", "parallel"):
        run = RUNS[catalogue][name]
        print(f"| {title} | {run['workers']} | {run['lanes'] or 'default'} | "
              f"{run['median']:.5f} | {run['peak_kib']:,} |")
