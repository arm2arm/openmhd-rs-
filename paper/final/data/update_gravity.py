#!/usr/bin/env python3
"""Rebuild the GADGET-4 comparison table in section 3 from the archived measurements.

Run from paper/final. With --check it only reports whether the table is current.
Both rows use the same estimator, limits and GADGET-4 reference.
"""
import json
import sys
import tarfile
from pathlib import Path

PAPER = Path(__file__).resolve().parents[1]
ARCHIVE = PAPER.parents[1] / "tests/reference/c1_nonlinear_clock"
SHARED = "tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/epoch-{}.json"
START, END = "% begin gadget\n", "% end gadget\n"


def signed(bands):
    """Candidate over reference minus one, in per cent."""
    values = [100 * (b["candidate_power"] / b["reference_power"] - 1) for b in bands]
    for value, band in zip(values, bands):
        assert abs(abs(value) - 100 * band["relative_difference"]) < 1e-9
    return values


def line(name, epochs, haloes):
    differences = [signed(bands) for bands in epochs]
    passed = sum(b["passed"] for bands in epochs for b in bands)
    counts = [f"{haloes[k]['candidate']} / {haloes[k]['reference']}" for k in ("128", "256")]
    cells = [name, *(f"${v:+.2f}$" for v in differences[-1]),
             f"{max(abs(v) for row in differences for v in row):.2f}", f"{passed}/12", *counts]
    return "    " + " & ".join(cells) + r" \\" + "\n"


def rows():
    with tarfile.open(ARCHIVE / "matched-3dc41ea718.tar.gz") as bundle:
        old = [json.load(bundle.extractfile(SHARED.format(n))) for n in (1, 2, 3)]
    new = json.loads((ARCHIVE / "adaptive-1d7e6b3b46/full/results.json").read_text())["epochs"]
    pairs = [epoch["pairs"]["matched"] for epoch in new]
    assert [round(e["scale_factor"], 6) for e in old] == [round(e["scale_factor"], 6) for e in new]
    for a, b in zip(old, pairs):   # one reference spectrum for both rows
        for x, y in zip(a["powers"]["matched"], b["power"]):
            assert abs(x["reference_power"] / y["reference_power"] - 1) < 1e-12
    return (line("Shared", [e["powers"]["matched"] for e in old], old[-1]["halo_tests"]["matched"])
            + line("Adaptive", [p["power"] for p in pairs], pairs[-1]["haloes"]))


if __name__ == "__main__":
    path = PAPER / "sections/03_verification.tex"
    text = path.read_text()
    assert text.count(START) == text.count(END) == 1
    head, rest = text.split(START)
    result = head + START + rows() + END + rest.split(END)[1]
    if "--check" in sys.argv[1:]:
        sys.exit(0 if result == text else "out of date: 03_verification")
    path.write_text(result)
