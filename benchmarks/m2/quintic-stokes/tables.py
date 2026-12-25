#!/usr/bin/env python3
"""Print the tables of README.md from review.json."""

import json
import math
import sys
from pathlib import Path

REVIEW = json.loads(Path(__file__).with_name("review.json").read_text())
CASES = REVIEW["measurements"]
SIGNED = REVIEW["signed"]
FITS = {"cell_ls": "cell fit", "face_mean": "arithmetic face", "face_limited": "limited face"}


def analytic(family, size, fit):
    """RMS of one divergence of the analytic cell averages."""
    return math.sqrt(SIGNED[family][f"n{size}"]["fidelity"]["quintic"][fit]["baseline"])


def fields():
    for family in ("xy", "xyz"):
        for fit, name in FITS.items():
            pairs = [[analytic(family, size, fit) for size in (8, 16)]]
            pairs += [[case[f]["rms"][fit] for case in CASES[family]] for f in ("cubic", "quintic")]
            print(f"| {family}, {name} |", " | ".join("{:.5f} → {:.5f}".format(*p) for p in pairs), "|")


def wave():
    rms = [case["quintic"]["rms"] for case in CASES["wave"]]
    free = [math.sqrt(SIGNED["wave"][f"n{n}"]["limiter"]["quintic"]["baseline"]) for n in (8, 16)]
    rows = {name.capitalize(): [r[fit] for r in rms] for fit, name in FITS.items()}
    controls = {
        "Extrapolated face before clipping": free,
        "Limited face on analytic averages": [analytic("wave", n, "face_limited") for n in (8, 16)],
    }
    for name, (coarse, fine) in (rows | controls).items():
        trend = "Control" if name in controls else "Pass" if fine < coarse else "Fail"
        print(f"| {name} | {coarse:.6f} | {fine:.6f} | {trend} |")


def percent(value):
    value *= 100
    digits = 4 if value >= 1 else 3 - math.floor(math.log10(value))
    return f"{value:.{digits}f}%"


def errors():
    names = {
        "xy": "Localized xy",
        "xyz": "Localized xyz",
        "wave": "Irregular wave",
        "cube": "Regular wave",
        "o02": "O02, seed 1",
    }
    for family, name in names.items():
        verdict = REVIEW["verdict"][family]
        cells = [percent(case["quintic"]["relative_l1"]) for case in CASES[family]]
        rising = [fit for fit, falls in verdict["raw_decreasing"][0].items() if not falls]
        if verdict["release_32"]:
            first, *_, last = verdict["candidate_errors"]
            order, text = f"{math.log2(first / last) / 2:.3f}", "Static pass"
            assert verdict["ladder_passed"] and not rising
        else:
            cells.append("Held")
            order = "—"
            text = "Three increases" if len(rising) == 3 else "Limited increase"
            assert len(rising) == 3 or rising == ["face_limited"]
        print(f"| {name} |", " | ".join([*cells, order, text]), "|")


{"fields": fields, "wave": wave, "errors": errors}[sys.argv[1]]()
