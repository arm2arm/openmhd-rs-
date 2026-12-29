#!/usr/bin/env python3
"""Separate the time discretization of a linear mode from archived MHD wave errors."""

import argparse
import json
import math
from pathlib import Path

from check import EPS, GUIDE, START, records, reference, require
from width import review


OMEGA = math.tau * GUIDE
REVISION = "053358300297ab2c4a4fd7ad478c8bce1f32b3e9"


def clock(a, b):
    """Exact EdS drift duration and scale factor at the drift midpoint."""
    require(0 < a < b and math.isfinite(b), "invalid scale interval")
    left, right = 1 / math.sqrt(a), 1 / math.sqrt(b)
    return 2 * (left - right), (2 / (left + right))**2


def rotation(state, a, dt):
    """Exact frozen-a linear operator, in Q and comoving F."""
    q, f = state
    root = math.sqrt(a)
    angle = OMEGA * root * dt
    c, s = math.cos(angle), math.sin(angle)
    return c * q - root * s * f, c * f + s * q / root


def heun(state, a, dt):
    """Degree-two stability polynomial for the same frozen operator."""
    q, f = state
    h = OMEGA * dt
    diagonal = 1 - a * h**2 / 2
    return diagonal * q - a * h * f, diagonal * f + h * q


def decompose(exact, frozen, stepped, mode, rms):
    """All signed amplitudes use the same continuum normalization."""
    measured = mode["amplitude"]
    freeze = (frozen - exact) / exact
    heun_increment = (stepped - frozen) / exact
    time = (stepped - exact) / exact
    remaining = measured - time
    quadrature, outside = mode["quadrature"], mode["outside"]
    residual = math.hypot(remaining, quadrature, outside)
    require(abs(math.fsum([freeze, heun_increment, remaining]) - measured) < 1e-13,
            "signed amplitude decomposition")
    require(abs(math.hypot(measured, quadrature, outside) - rms) < 1e-13,
            "measured vector norm")
    size = abs(time) + abs(remaining)
    return dict(measured=measured, freeze=freeze, heun_increment=heun_increment,
                time=time, remaining=remaining, quadrature=quadrature, outside=outside,
                remaining_rms=residual, measured_rms=rms,
                cancellation_ratio=abs(measured) / size if size else None)


def wave(path, case, report):
    steps = [v for _, v in records(path, case, ("EXPAND ",))]
    n = int(steps[0][0])
    # Include exactly the same cell-average filter in all three amplitudes.
    k = math.pi / n
    frozen = stepped = (EPS * math.sin(k) / k, 0.)
    a, tau, difference = START, 0., 0.
    for row in steps:
        b, end = row[2:4]
        dt, middle = clock(a, b)
        require(end > tau, "non-increasing archived clock")
        difference = max(difference, abs(dt - (end - tau)))
        frozen = rotation(frozen, middle, dt)
        stepped = heun(stepped, middle, dt)
        a, tau = b, end
    # The original 1e-13 clock guard is on cumulative times. Two adjacent
    # samples may therefore differ by 2e-13 in their interval.
    require(difference < 2e-13, "drift interval mismatch")
    exact = reference(n)
    fields = {key: decompose(exact[i], frozen[i], stepped[i], report[key + "_mode"],
                             report[key + "_error"])
              for i, key in enumerate(("q", "field"))}
    return dict(n=n, side=8 if "wide" in case else 4, intervals=len(steps),
                max_interval_clock_error=difference, measured_joint=report["joint"],
                remaining_joint=math.hypot(*(v["remaining_rms"] for v in fields.values())),
                **fields)


def contrast(first, second):
    return {field: {key: first[field][key] - second[field][key]
                    for key in ("measured", "time", "remaining")}
            for field in ("q", "field")}


def analyze(directory):
    receipt = json.loads((directory / "provenance.json").read_text())
    require(receipt["revision"] == REVISION, "wrong reset series")
    for case, run in receipt["runs"].items():
        require(run["return_code"] == 0
                and run["inputs"]["solver"] == receipt["binaries"]["magnetic_expansion"]
                and run["args"] == ["./solver", case, "--exact", "--nocapture"],
                f"{case}: wrong job or executable")
    original = review(directory)
    require(original["individual_pass"] and original["clocks_pass"], "failed archive prerequisite")
    require(original["original_ladder"] == [True, False]
            and original["fixed_width_pairs"] == [False, True], "unexpected archive verdict")
    waves = {name: wave(directory / (name + ".txt"), name, report)
             for name, report in original["cases"].items() if "wave_pass" in report}
    pairs = {
        "clock_16": ("alfven_16", "alfven_16_half_step"),
        "clock_32_wide": ("alfven_32_wide", "alfven_32_wide_half_step"),
        "width_32": ("alfven_32", "alfven_32_wide"),
        "resolution_at_64": ("alfven_16_half_step", "alfven_32_wide"),
    }
    differences = {label: contrast(waves[first], waves[second])
                   for label, (first, second) in pairs.items()}
    for label in ("width_32", "resolution_at_64"):
        require(all(abs(row["time"]) < 1e-13 for row in differences[label].values()),
                f"{label}: time-only map depends on the mesh")
    return dict(revision=REVISION, original_ladder=original["original_ladder"],
                fixed_width_pairs=original["fixed_width_pairs"], waves=waves,
                signed_differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    print(json.dumps(analyze(parser.parse_args().directory), indent=2, allow_nan=False))
