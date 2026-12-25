#!/usr/bin/env python3
"""Rebuild the tables from the two stored runs. usage: tables.py exact | decisions"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def exact():
    run = json.loads((HERE / "v1.json").read_text(encoding="utf-8"))
    seed = 20261122
    rms = {case["n"]: case["exact"] for case in run["cases"] if case["seed"] == seed}
    for name, key in (("Arithmetic face", "face_mean"), ("Cell fit", "cell_ls"),
                      ("Affine face, no limiter", "face_unlimited"), ("Limited face", "face_limited")):
        cells = [f"{rms[n][key]:.3f}" for n in (8, 16, 32, 64)]
        print("| " + " | ".join([name, *cells, f"{run['orders'][str(seed)][key][-1]:.2f}"]) + " |")


NAMES = {
    "rough second order": "Rough, second order",
    "recovering amplitude": "Amplitude recovering at second order",
    "rough order 1.5": "Rough, order 1.5",
    "smooth first order": "Smooth, first order",
    "sparse spikes": "Sparse spikes with second-order L1",
    "decaying amplitude": "Decaying amplitude",
}


def decisions():
    run = json.loads((HERE / "v2.json").read_text(encoding="utf-8"))
    for key, name in NAMES.items():
        # Only the two second-order errors should pass.
        good = key in ("rough second order", "recovering amplitude")
        paired = sum(row["joint"] == good for row in run["decisions"][key])
        raw = sum(row["joint_raw"] == good for row in run["decisions"][key])
        cell = f"{raw} of 3" if raw == 3 else f"**{raw} of 3**"
        print(f"| {name} | {'Yes' if good else 'No'} | {paired} of 3 | {cell} |")


if __name__ == "__main__":
    {"exact": exact, "decisions": decisions}[sys.argv[1]]()
