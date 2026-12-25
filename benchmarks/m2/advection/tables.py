#!/usr/bin/env python3
"""Print tables of LOW_DISSIPATION_POINT.md and COMPACT_FIELDS.md from the stored results."""

import json
import math
import sys
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[3] / "tests/reference"
BOX = REFERENCE / "m2c_one_box_transport"
LOW = BOX / "low-dissipation-point-v1"
FIELDS = REFERENCE / "m2c_compact_fields/20261202-low-dissipation"


def load(folder, name):
    return json.loads((folder / f"{name}.json").read_text())


def row(*cells):
    print("|", " | ".join(cells), "|")


# The one-box periodic field


def blend():
    pair = load(BOX / "blended-upwind-point-v1", "deforming-pair")["results"]
    modes = load(BOX / "blended-upwind-point-v1", "deforming-mode-sensitivity")["results"]
    names = [f"n{n}-fresh-a-deforming-zero" for n in (8, 16)]
    evolved = [pair[name]["result"]["divergence"]["face_mean"]["rms"] for name in names]
    row("Evolved potential", *(f"{value:.5f}" for value in evolved))
    for title, key in (
        ("Exact amplitudes with measured phases", "amplitudes_restored"),
        ("Exact phases with measured amplitudes", "phases_restored"),
        ("Exact translated potential", "exact"),
    ):
        values = [modes[name]["result"]["mean_face"][key]["rms"] for name in names]
        row(title, *(f"{value:.5f}" for value in values))


def rates():
    results = load(LOW, "frozen-rates")["results"]
    for n, name in ((8, "8³"), (16, "16³")):
        measures = results[f"n{n}"]["result"]["measures"]
        old, new = (
            measures[f"{profile}-point-v1"]["mean_decay"]
            for profile in ("blended-upwind", "low-dissipation")
        )
        row(name, f"{old:.7f}", f"{new:.7f}", f"{100 * (1 - new / old):.2f}%")


ESTIMATES = {
    "cell_ls": "Cell least-squares",
    "face_limited": "Limited-face",
    "face_mean": "Mean-face",
}


def pilots():
    levels = {
        "fixed": load(LOW, "fixed-ladder")["independent"]["decision"]["levels"],
        "deforming": load(LOW / "ladders", "fresh-a-deforming-zero")["decision"]["levels"][:2],
    }
    ladders = {ladder["family"]: ladder for ladder in strict()}
    errors = [ladders[f"fresh-a-{motion}-zero"]["relative_l1"] for motion in levels]
    row(
        "Normalized magnetic L1",
        *(
            " → ".join(f"{e:.5f}" for e in values[: len(levels[motion])])
            for motion, values in zip(levels, errors, strict=True)
        ),
    )
    for key, name in ESTIMATES.items():
        row(
            f"{name} divergence RMS",
            *(" → ".join(f"{x['dimensional_rms'][key]:.5f}" for x in r) for r in levels.values()),
        )


def strict():
    evidence = load(LOW, "f01-qualification")["evidence"]["strict_ladders"]
    assert all(ladder["passed"] for ladder in evidence)
    return evidence


def first():
    families = load(LOW, "first-refinements")["families"]
    for motion, title in MOTIONS.items():
        group = [family for name, family in families.items() if f"-{motion}-" in name]
        falls = sum(all(family["strict_divergence_decrease"].values()) for family in group)
        row(title, str(len(group)), str(falls), str(len(group) - falls))


MOTIONS = {"fixed": "Fixed", "comoving": "Rigid comoving", "deforming": "Deforming"}


def timing():
    rows = load(LOW, "deforming-step-timings")["rows"]
    for phase in (3, 7):
        for threads in (2, 4, 8):
            result = rows[f"t{phase}-cpu{threads}"]["result"]
            step = result["measurements"]["step"]
            visible = str(result["runtime"]["visible_cpus"])
            seconds = [step[f"{key}seconds"] for key in ("geometry_", "native_", "")]
            row(f"{phase}/8", str(threads), *(f"{s:.2f}" for s in seconds), visible)


def deforming():
    levels = load(LOW / "ladders", "fresh-a-deforming-zero")["decision"]["levels"]
    for key, name in (
        ("cell_ls", "Cell least-squares"),
        ("face_mean", "Mean face"),
        ("face_limited", "Limited face"),
    ):
        row(name, *(f"{level['dimensional_rms'][key]:.5f}" for level in levels))


def regular():
    ladders = {ladder["family"]: ladder for ladder in strict()}
    for field in ("zero", "imposed"):
        ladder = ladders[f"regular-deforming-{field}"]
        order, error = ladder["finest_three_order"], ladder["relative_l1"][2]
        row(field, f"{order:.2f}", f"{100 * error:.3f}%")


def spread(values, digits):
    low, high = (f"{value:.{digits}f}" for value in (min(values), max(values)))
    return low if low == high else f"{low}–{high}"


def qualified():
    for motion, title in MOTIONS.items():
        group = [ladder for ladder in strict() if f"-{motion}-" in ladder["family"]]
        count = f"{len(group)} of {len(group)}{'' if motion == 'deforming' else ' irregular'}"
        row(
            title,
            count,
            spread([ladder["finest_three_order"] for ladder in group], 2),
            spread([100 * ladder["relative_l1"][2] for ladder in group], 3) + "%",
        )


# Compact fields, with errors in 1e-6 code units


def micro(value, digits=2):
    """A value, or the middle of its enclosure."""
    if isinstance(value, list):
        value = sum(value) / 2
    return f"{1e6 * value:.{digits}f}"


def floor(value, digits):
    return f"{math.floor(value * 10**digits) / 10**digits:.{digits}f}"


def spheres():
    ladders = load(FIELDS, "index")["ladders"]
    for motion, title in MOTIONS.items():
        lows = [
            ladder["trend"]["order_interval"][0]
            for name, ladder in ladders.items()
            if name.startswith(f"f02-{motion}-") and name.endswith("sphere")
            if ladder["passed"] is False
        ]
        row(title, str(len(lows)), spread(lows, 3), "1.8")


def split():
    results = load(FIELDS, "index")["stationary"]["results"]
    for name, title in (
        ("fixed-regular", "Fixed, regular"),
        ("comoving-original", "Rigid, original seed"),
        ("deforming-original", "Deforming, original seed"),
    ):
        case = results[f"f02-{name}-sphere-n32"]["decision"]
        moved = case["transported_a_curl_l1"]
        row(
            title,
            micro(case["total_b_l1_interval"]),
            micro(case["spatial_curl_l1_interval"]),
            "<0.001" if moved < 1e-9 else micro(moved),
        )


def halved():
    results = load(FIELDS, "fixed-time-results")["results"]
    for n, name in ((8, "8³"), (16, "16³")):
        case = results[f"n{n}-factor2"]["decision"]
        keys = ("original_b_l1_interval", "b_l1_interval", "b_l1_change_at_same_n")
        row(name, *(micro(case[key]) for key in keys))


def ladder(title, cases, key, order, digits=(2, 2, 2)):
    values = [micro(case["result"][key], d) for case, d in zip(cases, digits, strict=True)]
    row(title, *values, f"{order:.3f}")


def levels(study):
    return [study[str(n)] for n in (8, 16, 32)]


def probes():
    studies = load(FIELDS, "spatial-probe-results")["studies"]
    for title, key in (
        ("Cubic shared face, rigid original seed", "cubic-face"),
        ("Quintic characteristic transport, fixed regular", "fixed-characteristic"),
    ):
        study = studies[key]
        ladder(title, levels(study["records"]), "magnetic_l1", study["minimum_order"])


def compensated():
    studies = load(FIELDS, "compensated-probe-results")["studies"]
    start = load(FIELDS, "index")["ladders"]["f02-fixed-regular-sphere"]
    ladder(
        "Original low-dissipation transport",
        levels(studies["quintic"]["results"]),
        "original_magnetic_l1",
        start["trend"]["order_interval"][0],
    )
    for title, key in (("Compensated quintic", "quintic"), ("Compensated seventh-degree", "seventh")):
        study = studies[key]
        ladder(title, levels(study["results"]), "magnetic_l1", study["conservative_order"])


def tetrahedra():
    spline = load(FIELDS, "fixed-jittered-spline-pullback-results")["results"]
    linear = load(FIELDS, "fixed-jittered-tetrahedral-results")["results"]
    quadratic = load(FIELDS, "fixed-jittered-quadratic-tetrahedra-results")["results"]
    for title, cases, key in (
        (
            "Original low-dissipation transport",
            [spline["8"], spline["16"]],
            "original_magnetic_l1",
        ),
        ("Bounded four-donor compensation", [linear["8"], linear["16"]], "magnetic_l1"),
        (
            "Quadratic tetrahedron",
            [quadratic[f"quadratic-n{n}"] for n in (8, 16)],
            "magnetic_l1",
        ),
        (
            "Compensated quadratic tetrahedron",
            [quadratic[f"compensated-n{n}"] for n in (8, 16)],
            "magnetic_l1",
        ),
    ):
        row(title, *(micro(case["result"][key]) for case in cases))


def pullback():
    spline = load(FIELDS, "fixed-jittered-spline-pullback-results")
    cubic = load(FIELDS, "fixed-jittered-cubic-pullback-results")
    start = load(FIELDS, "index")["ladders"]["f02-fixed-original-sphere"]
    ladder(
        "Original low-dissipation transport",
        levels(spline["results"]),
        "original_magnetic_l1",
        start["trend"]["order_interval"][0],
    )
    ladder(
        "Spline pullback and original curl",
        levels(spline["results"]),
        "magnetic_l1",
        spline["conservative_order"],
    )
    ladder(
        "Same spline pullback and cubic shared-face curl",
        levels(cubic["results"]),
        "cubic_curl_l1",
        cubic["conservative_order"],
        (2, 2, 3),
    )


def fractional(name, key, timed):
    study = load(FIELDS, name)
    for motion, title in (("fixed", "Fixed"), ("deforming", "Prescribed shear")):
        cases = [study["results"][f"f02-{motion}-original-sphere-n{n}"]["result"] for n in (8, 16, 32)]
        cells = [micro(case[key], d) for case, d in zip(cases, (2, 2, 3), strict=True)]
        cells.append(f"{study['verdicts'][motion]['conservative_order']:.3f}")
        if timed:
            face, cell = (cases[2][f"{fit}_fit_seconds"] for fit in ("face", "cell"))
            cells.append(f"{face:.2f} s to {cell:.2f} s")
        row(title, *cells)


def shared():
    fractional("sphere-fractional-spline-cubic-results", "cubic_magnetic_l1", False)


def cellwise():
    fractional("sphere-fractional-cellwise-curl-results", "cell_fit_magnetic_l1", True)


NATIVE = {
    "fixed-sphere": "Fixed sphere",
    "comoving-sphere": "Comoving sphere",
    "deforming-sphere": "Deforming sphere",
    "deforming-tube-z": "Deforming axial tube $z$",
}


def pilot():
    study = load(FIELDS, "characteristic-pilot-results")
    reviews = study["independent_reviews"]["results"]
    for key, title in NATIVE.items():
        cells = [
            micro(reviews[f"{key}-n{n}"]["result"]["measurements"]["magnetic_l1"]) for n in (8, 16)
        ]
        row(title, *cells, f"{study['pairs'][key]['conservative_pair_order']:.3f}")


def characteristic():
    study = load(FIELDS, "characteristic-fine-results")
    rules = {
        "fixed-sphere": "order at least 1.8",
        "comoving-sphere": "order and discrete drift",
        "deforming-sphere": "order at least 1.8",
        "deforming-tube-z": "strict decrease at both refinements",
    }
    for key, title in NATIVE.items():
        result = study["ladders"]["results"][key]["result"]
        low = result["trend"]["order_interval"][0]
        falls = all(result["trend"]["adjacent_errors_strictly_decrease"])
        assert result["passed"] and falls and (low >= 1.8 or "tube" in key)
        error = study["independent_reviews"]["results"][f"{key}-n32"]["result"]["measurements"]
        row(title, micro(error["magnetic_l1"], 3), floor(low, 4), f"Pass, {rules[key]}")


TABLES = {
    f.__name__: f
    for f in (blend, rates, pilots, first, timing, deforming, regular, qualified)
    + (spheres, split, halved, probes, compensated, tetrahedra, pullback)
    + (shared, cellwise, pilot, characteristic)
}

if __name__ == "__main__":
    TABLES[sys.argv[1]]()
