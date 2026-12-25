#!/usr/bin/env python3
"""Rebuild the tables from report.json. usage: tables.py changes | cosines"""

import json
import sys
from pathlib import Path

FAMILIES = json.loads(Path(__file__).with_name("report.json").read_text(encoding="utf-8"))["families"]


def changes():
    def line(name, direction, prediction):
        cells = []
        for part in ("slope", "finite"):
            pair = [prediction[part][k] for k in ("predicted", "observed")]
            cells.append(" / ".join(f"{v:+.6f}" for v in pair))
        print("| " + " | ".join([name, direction, *cells]).replace("-", "−") + " |")

    for family, data in FAMILIES.items():
        for n, level in zip(("8³", "16³"), data["levels"]):
            line(f"{family} {n}", "Screened", level["screened_prediction"])
    for family, data in FAMILIES.items():
        line(f"{family} 16³", "With reference", data["levels"][1]["axial_with_reference"]["prediction"])


def cosines():
    for family, data in FAMILIES.items():
        for n, level in zip(("8³", "16³"), data["levels"]):
            cells = []
            for region in ("all", "plateau", "cutoff", "exterior"):
                pair = [level["region_cosines"][region][k] for k in ("withheld", "quintic")]
                cells.append(" → ".join(f"{v:.3f}".replace("0.", ".", 1) for v in pair).replace("-", "−"))
            print(f"| {family} {n} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    {"changes": changes, "cosines": cosines}[sys.argv[1]]()
