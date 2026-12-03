#!/usr/bin/env python3
"""Review the committed slab paths against a separate scalar time integral."""

import argparse
from decimal import Decimal as D, localcontext
from fractions import Fraction
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import struct


END = D(1) / 256
SMALLEST_SIDE = D("0.75")
COUNTS = (1, 2, 4, 8, 16)
POSITION_TOLERANCE = D("1e-5") * SMALLEST_SIDE
STATE_TOLERANCE = D("1e-10")
REFERENCE_WIDTH = D("1e-13")
INITIAL_X = (D(1) / 16, D(5) / 16, D(11) / 16)
TRANSVERSE = (D(1) / 8, D(3) / 8, D(5) / 8)
PREDICTED = "midpoint-predicted-frozen-path-v1"
ROUNDED_ENDPOINT = "midpoint-rounded-endpoint-frozen-path-v1"


def word(value):
    if not re.fullmatch(r"[0-9a-f]{16}", value):
        raise ValueError("invalid binary64 word")
    number = struct.unpack(">d", bytes.fromhex(value))[0]
    if not math.isfinite(number):
        raise ValueError("nonfinite trace value")
    return D.from_float(number)


def time_integral(left, right):
    # T'(d) is the inverse speed of the two symmetrically moving columns.
    # On d in [1/8, 0.126] its second derivative is bounded by 32768.
    subdivisions = 1024
    step = (right - left) / subdivisions
    total = D(0)
    for i in range(subdivisions):
        d = left + (D(i) + D("0.5")) * step
        volume = (D("0.5") + d) / 32
        offset = (D("0.5") - 3 * d) / 4
        h_squared = (volume.ln() * 2 / 3).exp()
        total += 2 * (h_squared + offset * offset).sqrt() / offset
    estimate = step * total
    error = D(32768) * (right - left) ** 3 / (24 * subdivisions ** 2) + D("1e-45")
    return estimate, error


@lru_cache(maxsize=max(COUNTS) + 1)
def half_gap(time):
    initial = D(1) / 8
    low, high = initial, initial + time / 16
    if time == 0:
        return low, high
    for _ in range(52):
        middle = (low + high) / 2
        observed, uncertainty = time_integral(initial, middle)
        if observed + uncertainty < time:
            low = middle
        elif observed - uncertainty > time:
            high = middle
        else:
            # The speed on this interval is at most 1/16.
            radius = (abs(observed - time) + uncertainty) / 16
            return max(low, middle - radius), min(high, middle + radius)
    return low, high


def chord_endpoints(lines, n, positions, dt):
    result, perturbation = [], Fraction(0)
    h = float(dt)
    for i, position in enumerate(positions):
        prefix = [str(n), f"{303:016x}{i:016x}"]
        motion, chord = next(lines).split(), next(lines).split()
        if len(motion) != 16 or motion[:3] != ["MOTION", *prefix] or len(chord) != 6 or chord[:3] != ["CHORD", *prefix]:
            raise ValueError("missing original predictor words or applied chord")
        predicted, applied = map(word, motion[13:]), map(word, chord[3:])
        end = []
        for x, v, w in zip(position, predicted, applied):
            displacement = float(v) * h
            rounded = float(x) + displacement
            target = D.from_float(rounded)
            exact = Fraction(x) + Fraction(v) * Fraction(dt)
            error = abs(Fraction(target) - exact)
            roundoff = (Fraction(math.ulp(displacement)) + Fraction(math.ulp(rounded))) / 2
            if Fraction(x) + Fraction(w) * Fraction(dt) != Fraction(target) or error > roundoff:
                raise ValueError("affine chord differs from the intended rounded endpoint")
            perturbation = max(perturbation, error)
            end.append(target)
        result.append(tuple(end))
    if next(lines).split() != ["CERTIFICATE", str(n), "81", "1"]:
        raise ValueError("the manufactured slab must preserve its 81 product faces")
    return result, perturbation


def review(trace, profile=PREDICTED):
    data = trace.read_bytes()
    lines = iter(data.decode("ascii").splitlines())
    header = next(lines).split()
    if len(header) != 4 or header[:2] != ["m2c-midpoint-slab-v1", profile] or word(header[3]) != END:
        raise ValueError("unexpected slab profile or terminal time")
    count = int(header[2])
    if count not in COUNTS or str(count) != header[2]:
        raise ValueError("unexpected macro refinement")
    max_history, max_state, max_volume, max_uncertainty = D(0), D(0), D(0), D(0)
    positions, max_perturbation = [], Fraction(0)
    for n in range(count + 1):
        time = n * END / count
        if n and profile == ROUNDED_ENDPOINT:
            expected, perturbation = chord_endpoints(lines, n, positions, END / count)
            max_perturbation = max(max_perturbation, perturbation)
        if n and next(lines).split() != ["BRANCH", str(n), "256", "512", "1024"]:
            raise ValueError("incomplete or unexpected nested physical schedule")
        low, high = half_gap(time)
        center = D(3) / 16
        bounds = ((center - high, center - low), (center + low, center + high),
                  (INITIAL_X[2], INITIAL_X[2]))
        max_uncertainty = max(max_uncertainty, high - low)
        cells = []
        positions = []
        endpoint_lower, endpoint_upper = D(0), D(0)
        for i in range(27):
            fields = next(lines).split()
            if len(fields) != 19 or fields[:6] != ["CELL", str(n), f"{303:016x}{i:016x}", "0", "0", "0"]:
                raise ValueError("unexpected cell identity, macro index or winding")
            t, x, y, z, volume, rho, pressure, vx, vy, vz, bx, by, bz = map(word, fields[6:])
            if t != time or volume <= 0 or not 0 < x < 1:
                raise ValueError("wrong sample time or invalid geometry")
            positions.append((x, y, z))
            if n and profile == ROUNDED_ENDPOINT and positions[-1] != expected[i]:
                raise ValueError("committed position differs from the exact selected chord")
            cells.append((x, volume))
            y_ref, z_ref = TRANSVERSE[i // 3 % 3], TRANSVERSE[i // 9]
            if not n and (x, y, z) != (INITIAL_X[i % 3], y_ref, z_ref):
                raise ValueError("initial generator positions differ")
            lower, upper = bounds[i % 3]
            axial_min = max(D(0), lower - x, x - upper)
            axial_max = max(abs(x - lower), abs(x - upper))
            yz2 = (y - y_ref) ** 2 + (z - z_ref) ** 2
            endpoint_lower = max(endpoint_lower, (axial_min ** 2 + yz2).sqrt())
            endpoint_upper = max(endpoint_upper, (axial_max ** 2 + yz2).sqrt())
            state_error = max(abs(a - b) for a, b in zip(
                (rho, pressure, vx, vy, vz, bx, by, bz),
                (1, D("0.5"), 0, 0, 0, 1, 1, 1),
            ))
            max_state = max(max_state, state_error)
        max_history = max(max_history, endpoint_upper)
        for first in range(0, 27, 3):
            row = cells[first:first + 3]
            positions = [x for x, _ in row]
            if not positions[0] < positions[1] < positions[2]:
                raise ValueError("column order changed")
            for col, (_, measured) in enumerate(row):
                previous = positions[col - 1] - (col == 0)
                following = positions[(col + 1) % 3] + (col == 2)
                max_volume = max(max_volume, abs(measured - (following - previous) / 32))
    if next(lines, None) is not None:
        raise ValueError("unexpected records after terminal time")
    result = dict(
        steps=count,
        trace_sha256=hashlib.sha256(data).hexdigest(),
        endpoint_error=[endpoint_lower, endpoint_upper],
        max_history_error=max_history,
        max_primitive_error=max_state,
        max_volume_error=max_volume,
        max_reference_width=max_uncertainty,
        passed=(max_history <= POSITION_TOLERANCE and max_uncertainty <= REFERENCE_WIDTH
                and max_state <= STATE_TOLERANCE and max_volume <= STATE_TOLERANCE),
    )
    if profile == ROUNDED_ENDPOINT:
        result["maximum_endpoint_rounding"] = D(max_perturbation.numerator) / D(max_perturbation.denominator)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("traces", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile", choices=(PREDICTED, ROUNDED_ENDPOINT), default=PREDICTED)
    args = parser.parse_args()
    with localcontext() as context:
        context.prec = 60
        cases = sorted((review(path, args.profile) for path in args.traces), key=lambda row: row["steps"])
        counts = tuple(row["steps"] for row in cases)
        complete = counts == COUNTS
        if not complete and len(counts) != 1:
            raise ValueError("provide one case or the five distinct registered refinements")
        orders = []
        for coarse, fine in zip(cases, cases[1:]):
            lower = coarse["endpoint_error"][0]
            upper = fine["endpoint_error"][1]
            orders.append((lower / upper).ln() / D(2).ln() if lower and upper else None)
        passed = all(row["passed"] for row in cases) and all(
            order is not None and order >= D("1.8") for order in orders
        )
    schema = "m2c-midpoint-rounded-slab-review-v1" if args.profile == ROUNDED_ENDPOINT else "m2c-midpoint-slab-review-v1"
    result = dict(schema=schema, cases=cases, order_lower_bounds=orders,
                  complete_ladder=complete, passed=passed, whole_M2c=False)
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, default=str, sort_keys=True, indent=2)
        stream.write("\n")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
