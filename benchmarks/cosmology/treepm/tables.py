#!/usr/bin/env python3
"""Print the result tables of README.md and SLABS.md from the stored receipts."""

import csv
import gzip
import json
import math
import statistics
import sys
from pathlib import Path

ARCHIVE = Path("tests/reference/c1_treepm")
DATA = Path(__file__).resolve().parents[3] / ARCHIVE
FORCES = DATA / "691690a5be"


def packed(name):
    return json.loads(gzip.decompress((DATA / name).read_bytes()))


def figures(value, digits=4):
    """A percentage with a fixed number of significant digits."""
    value = 100 * float(value)
    return f"{value:.{digits - 1 - math.floor(math.log10(value))}f}%"


def power(value):
    mantissa, exponent = f"{value:.2e}".split("e")
    raised = str(int(exponent)).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹"))
    return f"{mantissa} × 10{raised}"


def clouds():
    with (FORCES / "clouds.csv").open() as file:
        rows = {(row["order"], row["theta"]): row for row in csv.DictReader(file)}
    for theta in ("0.7", "0.5", "0.3", "0.15"):
        one, four = rows["Monopole", theta], rows["Quadrupole", theta]
        force = [float(row["combined_error"]) for row in (one, four)]
        cells = [f"{100 * e:.4f}%" if e >= 0.01 else figures(e) for e in force]
        print(
            f"| {theta} | {cells[0]} | {cells[1]} | {figures(four['energy_error'])} "
            f"| {float(four['seconds']):.3f} |"
        )


def clocks():
    runs = json.loads((FORCES / "report.json").read_text())["clocks"]
    for names in (
        ("buckets", "quad", "tight"),
        ("bucket-half", "half", None),
        ("bucket-scaled", "quad-scaled", "tight-scaled"),
        ("bucket-quarter", "quad-quarter", "tight-quarter"),
    ):
        group = [runs[name] for name in names if name]
        command = group[0]["record"]["runs"][0]["command"]
        step, eta = command[-3], command[command.index("--block-step") + 1]
        (steps,) = {run["steps"] for run in group}
        levels = sorted({len(level) for run in group for level in run["levels"]})
        cells = [
            figures(runs[name]["comparisons"]["finer"]["momentum_l2"]) if name else "—"
            for name in names
        ]
        print(
            f"| {step} | {eta} | {steps} | {'–'.join(map(str, levels))} |",
            " | ".join(cells),
            "|",
        )


def nodes():
    raised = {16: ("16³", "32³"), 64: ("64³", "128³")}
    for side, (particles, mesh) in raised.items():
        run = json.loads((DATA / f"65e260a4fe/{side}.json").read_text())
        counts = run["multi"]["diag"]
        assert run["passed"] and counts["pairs"] == run["one"]["diag"]["pairs"]
        print(
            f"| [{particles}](../../../{ARCHIVE}/65e260a4fe/{side}.json) | {mesh} "
            f"| {int(counts['pairs']):,} | {int(counts['groups']):,} "
            f"| {power(run['relative']['total'])} "
            f"| {run['one']['wall']:.2f} | {run['multi']['wall']:.2f} |"
        )


def paired():
    for name in ("042b43b51e/paired-1689.json.gz", "3884ed1340/confirm-1691.json.gz"):
        run = packed(name)
        times = {"false": [], "true": []}
        for rows in zip(*(rank["iteration"] for rank in run["stats"]), strict=True):
            (overlap,) = {row["overlap"] for row in rows}
            times[overlap].append(max(float(row["total"]) for row in rows))
        a, b = (statistics.median(values) for values in times.values())
        print(
            f"| [{run['job']}](../../../{ARCHIVE}/{name}) |",
            " | ".join(", ".join(f"{t:.3f}" for t in values) for values in times.values()),
            f"| {a:.3f} | {b:.3f} | {100 * (1 - b / a):.1f}% |",
        )


def slabs():
    for case, name in zip(packed("f9bbcfd6ff/slabs.json.gz")["comparisons"], ("16³", "64³")):
        run = case["paired"]
        (received,) = set(run["received"])
        print(
            f"| {name} | {'32³' if case['side'] == 16 else '128³'} "
            f"| {1000 * run['root']['fft']:.3f} | {1000 * run['slab']['fft']:.3f} "
            f"| {run['root']['step']:.5f} | {run['slab']['step']:.5f} | {received:,} |"
        )


def differences():
    for case, name in zip(packed("f9bbcfd6ff/slabs.json.gz")["comparisons"], ("16³", "64³")):
        cells = [f"{case['relative'][k]:.4e}" for k in ("short", "potential", "total", "energy")]
        print(f"| {name} |", " | ".join(cells), "|")


TABLES = {f.__name__: f for f in (clouds, clocks, nodes, paired, slabs, differences)}
TABLES[sys.argv[1]]()
