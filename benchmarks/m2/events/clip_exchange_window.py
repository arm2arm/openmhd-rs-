"""Integrate an original piecewise-linear candidate rate between uncertain face events."""

import argparse
import gzip
import io
import json
from fractions import Fraction as F
from pathlib import Path

from review_exchange_path import GRID, NAMES, original_bodies, require, sha, word_number


def integrate(left, right, h, a=F(0), b=F(1)):
    """Signed and absolute integrals between local coordinates a and b."""
    require(
        0 <= a <= b <= 1 and h > 0,
        "positive physical step and ordered clipping coordinates",
    )
    x, y = left + a * (right - left), left + b * (right - left)
    length = (b - a) * h
    signed = length * (x + y) / 2
    if x * y >= 0:
        return signed, abs(signed)
    return signed, length * (x * x + y * y) / (2 * (abs(x) + abs(y)))


class Window:
    def __init__(self, birth, death):
        self.bl, self.bh = map(F, birth)
        self.dl, self.dh = map(F, death)
        require(
            self.bl <= self.bh < self.dl <= self.dh, "disjoint certified event brackets"
        )
        self.physical = [F(0), F(0)]
        self.native = [F(0), F(0)]
        self.core = [F(0), F(0)]
        self.strips = [F(0), F(0)]
        self.clock_bound = F(0)

    def advance(self, start, end, h, left, right):
        start, end, h, left, right = map(F, (start, end, h, left, right))
        require(start < end and h > 0, "increasing actual stage times")
        dt = end - start
        for total, width in ((self.physical, dt), (self.native, h)):
            s, j = integrate(left, right, width)
            total[0] += s
            total[1] += j
        self.clock_bound += abs(h - dt) * max(abs(left), abs(right))
        for total, a, b in (
            (self.core, self.bh, self.dl),
            (self.strips, self.bl, self.bh),
            (self.strips, self.dl, self.dh),
        ):
            lo, hi = max(start, a), min(end, b)
            if lo < hi:
                s, j = integrate(left, right, dt, (lo - start) / dt, (hi - start) / dt)
                total[0] += s
                total[1] += j

    def result(self):
        # Within the root strips any partial signed integral is between minus
        # all negative exposure and all positive exposure, even at a reversal.
        cs, cj = self.core
        rs, rj = self.strips
        signed = (cs + (rs - rj) / 2, cs + (rs + rj) / 2)
        absolute = (cj, cj + rj)
        s, j = self.physical
        require(
            j >= absolute[1] >= absolute[0] >= 0
            and rj >= abs(rs)
            and all(
                abs(a - b) <= self.clock_bound
                for a, b in zip(self.physical, self.native)
            ),
            "partition and clock-rounding enclosure",
        )
        return {
            "physical_full_signed": s,
            "physical_full_absolute": j,
            "native_full_signed": self.native[0],
            "native_full_absolute": self.native[1],
            "inside_signed": signed,
            "inside_absolute": absolute,
            "outside_signed": (s - signed[1], s - signed[0]),
            "outside_absolute": (j - absolute[1], j - absolute[0]),
            "rounding_upper": self.clock_bound,
        }


def error_bounds(band, original, positive_lower):
    lo, hi = band
    low, high = map(F, original)
    require(
        lo <= hi and low <= high and positive_lower > 0,
        "ordered physical comparison and positive normalization",
    )
    return {
        "difference": [str(lo - high), str(hi - low)],
        "relative_error_upper": str(
            max(abs(lo - high), abs(hi - low)) / positive_lower
        ),
    }


def compare(folder, raw, prior):
    literal, cert, area, mass, hashes = original_bodies(folder)
    require(
        prior["verified"] is True
        and prior["originals"] == hashes
        and prior["raw_sha256"] == sha(raw),
        "same separately verified native stage ledger",
    )
    dt = word_number(literal["dt"])
    birth, death = (tuple(F(v) * dt for v in p) for p in cert["root_s_bounds"])
    require(
        word_number(literal["t0"]) == 0 and 0 < birth[0] and death[1] < dt,
        "event inside physical macro interval",
    )
    windows = [Window(birth, death) for _ in NAMES]
    previous = None
    current = None
    positive = occupied = segments = 0
    printed = None
    for line in io.BytesIO(raw):
        row = line.decode("ascii").split()
        if row[0] in ("CLOCK", "REJECT", "FACE"):
            continue
        if row[0] == "STAGE":
            require(
                current is None and len(row) == 6 + len(NAMES) and printed is None,
                "unpaired stage",
            )
            tick = int(row[1])
            time = word_number(row[2])
            is_present = row[5] == "1"
            require(
                is_present == (row[4] == "0")
                and row[4] in ("0", "1")
                and row[5] in ("0", "1")
                and word_number(row[3]) == time
                and time == F.from_float(float(F(tick, GRID) * dt)),
                "actual rounded stage clock and face membership",
            )
            rates = (
                tuple(map(word_number, row[6:])) if is_present else (F(0),) * len(NAMES)
            )
            if is_present:
                positive += 1
            else:
                require(
                    all(v in ("0000000000000000", "8000000000000000") for v in row[6:]),
                    "absent face has zero rates",
                )
            current = tick, time, rates
            if previous is None:
                require(tick == time == 0, "initial physical stage")
                previous, current = current, None
        elif row[0] == "STEP":
            require(
                previous is not None
                and current is not None
                and len(row) == 5
                and printed is None,
                "step between recorded stages",
            )
            t0, t1 = previous[1], current[1]
            h = word_number(row[3])
            require(
                (int(row[1]), int(row[2])) == (previous[0], current[0])
                and t0 < t1
                and h == F.from_float(float(F(current[0] - previous[0], GRID) * dt)) > 0
                and word_number(row[4]) == h / 2,
                "original native increment and quadrature weight",
            )
            if any(previous[2]) or any(current[2]):
                occupied += 1
                for window, left, right in zip(windows, previous[2], current[2]):
                    window.advance(t0, t1, h, left, right)
            previous, current = current, None
            segments += 1
        else:
            require(
                row[0] == "EXCHANGE"
                and printed is None
                and current is None
                and len(row) == 2 + 2 * len(NAMES)
                and int(row[1]) == positive
                and previous is not None
                and previous[:2] == (GRID, dt),
                "unique complete native report",
            )
            printed = list(map(word_number, row[2:]))
    require(
        printed is not None
        and prior["knots"] == segments + 1
        and prior["positive_stages"] == positive
        and prior["positive_intervals"] == occupied,
        "all native stages and intervals",
    )
    channels = {name: w.result() for name, w in zip(NAMES, windows)}
    for j, name in enumerate(NAMES):
        result = channels[name]
        bound = F(16 * (occupied + 1), 1 << 52) * result["native_full_absolute"]
        for i, label in enumerate(("signed", "absolute")):
            actual = printed[i * len(NAMES) + j]
            require(
                abs(actual - result["native_full_" + label]) <= bound
                and float(actual)
                == prior["signed" if label == "signed" else "time_absolute"][name],
                "same original full-macro dose " + name,
            )
    ref = mass["physical_mass_exchange"]
    reports = {}
    for key, name, kind, bounds, scale in (
        ("area", "area", "absolute", area["area_time"], area["area_time"][0]),
        ("mass_absolute", "mass", "absolute", ref["Jcent"], ref["Jcent"][0]),
        ("mass_signed_centroid", "mass", "signed", ref["I_cent"], ref["Jcent"][0]),
        ("mass_signed_surface", "mass", "signed", ref["I_surface"], ref["Jcent"][0]),
    ):
        reports[key] = error_bounds(channels[name]["inside_" + kind], bounds, F(scale))
    data = {
        k: {
            name: ([str(q) for q in val] if isinstance(val, tuple) else str(val))
            for name, val in entry.items()
        }
        for k, entry in channels.items()
    }
    return {
        "schema": "m2c-analytic-exchange-contact-window-v1",
        "raw_sha256": sha(raw),
        "originals": hashes,
        "branch": prior["branch"],
        "level": prior["level"],
        "whole_macro_calibration_passed": prior["passed"],
        "physical_birth": list(map(str, birth)),
        "physical_death": list(map(str, death)),
        "channels": data,
        "comparisons": reports,
        "positive_stages": positive,
        "steps": segments,
        "one_percent_inside_contact": positive > 0
        and all(
            F(reports[n]["relative_error_upper"]) <= F(1, 100)
            for n in ("area", "mass_absolute")
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for n in ("inputs", "native", "prior", "output"):
        parser.add_argument(n, type=Path)
    args = parser.parse_args()
    report = compare(
        args.inputs,
        gzip.decompress(args.native.read_bytes()),
        json.loads(args.prior.read_bytes()),
    )
    args.output.write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
