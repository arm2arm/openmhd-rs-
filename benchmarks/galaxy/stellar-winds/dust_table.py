#!/usr/bin/env python3
"""Replay the integrated light loss from the four saved transmission vectors."""
import json
from math import isclose, log10
from pathlib import Path
import sys


def rows(summary):
    if summary["filters"] != ["f555w", "f438w", "f336w"]:
        raise ValueError("unexpected filter order")
    for run, label in (("kinetic", "With winds"), ("thermal", "Thermal only")):
        case = summary["cases"][run]
        if not (0 < case["dusty_cells"] <= case["gas_cells"] and
                0 <= case["max_relative_volume_error"] < 1.e-6 and case["dust_msun"] > 0):
            raise ValueError("invalid dust geometry")
        for view, eye in (("face", "+z"), ("edge", "-y")):
            data = case["views"][view]
            flux, mag = data["transmitted"], data["attenuation_mag"]
            if data["observer"] != eye or len(flux) != 3 or len(mag) != 3:
                raise ValueError("unexpected sightline or band count")
            for f, a in zip(flux, mag):
                if not (0 < f <= 1 and isclose(a, -2.5*log10(f), abs_tol=1.e-12)):
                    raise ValueError("integrated attenuation and transmission differ")
            removed = " | ".join(f"{1-f:.1%}" for f in flux)
            yield f"| {label} | {view.capitalize()}-on | {removed} | {mag[0]:.3f} |"


if __name__ == "__main__":
    table = list(rows(json.loads(Path(sys.argv[1]).read_text())))
    print("| Feedback | View | F555W lost | F438W lost | F336W lost | F555W attenuation (mag) |")
    print("|---|---|---:|---:|---:|---:|")
    print(*table, sep="\n")
