#!/usr/bin/env python3
"""Replay the three column ladders, sheared sheet and asymmetric wall test."""
from pathlib import Path
import math
import sys
from check import ROOT, require


def entries(folder, name, marker, count):
    lines = (folder / f"{name}.txt").read_text().splitlines()
    require(any("test result: ok. 1 passed; 0 failed" in line for line in lines), "failed test")
    data = [s.split(marker + " ", 1)[1].split() for s in lines if marker + " " in s]
    require(len(data) == count, "missing or repeated measurements")
    return data


def report(folder):
    print("| Density | Planes | Potential | Horizontal force | Vertical force |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for key, offset, wave in [("centred", "0", "false"), ("displaced", "2", "false"),
                              ("modulated", "0", "true")]:
        last = [math.inf] * 4
        for n, parts in zip([32, 64, 128], entries(folder, key, "COLUMN", 3)):
            require(parts[:3] == [offset, wave, str(n)] and len(parts) == 7, "incorrect profile")
            values = list(map(float, parts[3:]))
            for i, v in enumerate(values):
                if i in (1, 2) and wave == "false":
                    require(0 <= v < 2e-12, "mean layer has horizontal force")
                else:
                    require(0 <= v < last[i] and (n < 128 or v < 0.005), "column error")
            last = values
            x = f"{max(values[1:3]):.4g}" if wave == "true" else "—"
            print(f"| {key} | {n} | {values[0]:.4g} | {x} | {values[3]:.4g} |")
    samples = entries(folder, "sheared", "SHEET", 5)
    force, power = 0., 0.
    for t, row in zip([-0.28, 0., 0.17, 2/3, 1.], samples):
        actual, e, p = map(float, row)
        require(t == actual and 0 <= e < 2e-12 and abs(p) < 1e-8, "sheet force or shear power")
        force, power = max(force, e), max(power, abs(p))
    wall, heat, budget, identity, div = map(float, entries(folder, "restart", "WALL", 1)[0])
    require(all(map(math.isfinite, (wall, heat, budget, identity, div))) and
            wall < -1e-6 and heat > 0 and 0 <= budget < 1e-9 and abs(identity) < 1e-8
            and 0 <= div < 1e-10, "wall force or energy accounting")
    print()
    print(f"Maximum sheet error {force:.4g}. Maximum shear power error {power:.4g}.")
    print(f"Wall impulse {wall:.5g}. Heat removed {heat:.5g}. Maximum budget residual {budget:.4g}.")
    print(f"Gravity work residual {identity:.4g}. Centred divergence {div:.4g}.")


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "controls")
