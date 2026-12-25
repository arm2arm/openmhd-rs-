#!/usr/bin/env python3
"""Print the tables of RESULTS.md from the archived summaries."""

import json
import math
import sys
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parents[3] / "tests/reference/m4_adaptation"


def load(name):
    return json.loads((ARCHIVE / f"{name}.json").read_text())


RUNS = load("3616148cd5/comparison")["measurements"]
CASES = RUNS["cases"]


def bound(value):
    """An upper bound with three digits."""
    power = math.floor(math.log10(value))
    return f"{math.ceil(value / 10.0 ** (power - 2)) / 100:.2f}e−{-power} or less"


def mixed():
    moving = [CASES["mixed-4-rest"], CASES["mixed-4-boost"]]
    edits = [edit for case in moving for edit in case["edits"]]
    rows = {
        "Cross-bin face exchanges": f"{CASES['mixed-4-rest']['mixed_faces']:,}",
        "Largest normalized defect in mass, three momenta or energy": bound(
            max(case["budget"] for case in moving)
        ),
        "Largest independently reconstructed transfer error on box scales": bound(
            max(edit["transfer_error"] for edit in edits)
        ),
        "Largest relative overlap residual": bound(max(edit["closure"] for edit in edits)),
        "Largest relative volume closure error during motion": bound(
            max(case["clock_max"]["gcl"] for case in moving)
        ),
        "Largest component error of the volume mean B": bound(
            max(case["mean_field_error"] for case in moving)
        ),
        "Minimum density and pressure across saved states": "{:.5f} and {:.5f}".format(
            *(min(case["minima"][i] for case in moving) for i in (1, 2))
        ),
        "Largest difference after undoing the boost": bound(RUNS["boost_max"]),
        "Largest equal-clock versus mixed-clock difference": bound(RUNS["equal_max"]),
    }
    if RUNS["restart_identical"]:
        rows["Two checkpoint restorations versus uninterrupted trace"] = "Byte identical"
    for name, value in rows.items():
        print(f"| {name} | {value} |")


def patch():
    for name, key in (("After insertion", "clipped"), ("After removal", "restored")):
        coarse, fine = (CASES[f"patch-{n}-rest"]["errors"][key] for n in (4, 8))
        print(f"| {name} | {coarse:.6f} | {fine:.6f} | {coarse / fine:.2f} |")


def divergence():
    for name, key in (("with", "mixed"), ("without", "fixed")):
        peaks = CASES[f"{key}-4-rest"]["peak_rms_divergence"]
        print(f"| Mixed {name} edits |", " | ".join(f"{peak:.6f}" for peak in peaks), "|")


def cycles():
    cases = load("71d8e975f7/comparison")["measurements"]["cases"]
    sines = [cases[f"field-{n}-rest"] for n in (4, 8)]
    rows = {
        "Fluctuation energy immediately after insertion 1": [
            f"{100 * case['insertion_energy_drift'][0]:+.4g}%" for case in sines
        ],
        "Fluctuation energy after removal 8": [
            f"{100 * case['restored_energy_drift'][7]:+.4g}%" for case in sines
        ],
        "Relative volume RMS change in B after removal 8": [
            f"{100 * case['relative_rms_change']:.4g}%" for case in sines
        ],
    }
    for name, cells in rows.items():
        print(f"| {name} |", " | ".join(cells).replace("-", "−"), "|")


def ranks():
    names = {
        "prefix": "2 ranks to first pending flux",
        "restart": "4 ranks from pending flux",
        "direct": "4 ranks from initial conditions",
    }
    runs = [load(f"{name}/mpi")["segments"] for name in ("3616148cd5", "6737bf0462")]
    for key, name in names.items():
        cells = []
        for run in runs:
            rows = [line.split() for line in run[key]["rows"]]
            sweeps, faces = {row[3] for row in rows}, [int(row[4]) for row in rows]
            cells.append(f"{min(faces):,}–{max(faces):,}")
        print(f"| {name} | {' '.join(sweeps)} |", " | ".join(cells), "|")


def nodes():
    (case,) = load("6737bf0462/newton")["cases"]
    for name in ("prefix", "restart", "direct"):
        run = case[name]
        low, high = run["work_range"]
        print(
            f"| {name.capitalize()} | {run['ranks']} × {run['threads']} | {run['events']} "
            f"| {run['work']:,} | {low}–{high} | {run['seconds']:.2f} |"
        )


TABLES = {f.__name__: f for f in (mixed, patch, divergence, cycles, ranks, nodes)}
TABLES[sys.argv[1]]()
