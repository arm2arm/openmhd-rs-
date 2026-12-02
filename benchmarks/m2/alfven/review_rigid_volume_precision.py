"""Reconstruct the product-cell volumes at a retained rigid-wave GCL stop."""

import argparse
from fractions import Fraction as F
from itertools import product
import json
import math
from pathlib import Path

from evolution_inputs import catalog_rows, require, sha, velocity_words
from oblique_wave import END
from review_evolution import read_stage


def wrapped(coordinate, delta):
    if delta < 0. and -delta > coordinate:
        result = 1. + (coordinate + delta)
    elif delta > 0. and delta >= 1. - coordinate:
        result = delta - (1. - coordinate)
    else:
        result = coordinate + delta
    return 0. if result == 1. else result


def leading_gap(gap):
    """Reproduce the product half-gap's native leading-bit conversion."""
    shift = max(0, gap.numerator.bit_length() - 53)
    return float(F((gap.numerator >> shift) << shift, gap.denominator))


def lengths(positions, convert):
    ordered = sorted(positions)
    gaps = [(F(b) - F(a) + int(i == len(ordered) - 1)) / 2
            for i, (a, b) in enumerate(zip(ordered, ordered[1:] + ordered[:1]))]
    require(len(set(ordered)) == len(ordered) and min(gaps) > 0., "positive represented cyclic gaps")
    measure = {point: (gaps[i-1] + gaps[i], convert(gaps[i-1]) + convert(gaps[i]))
               for i, point in enumerate(ordered)}
    require(sum(exact for exact, _ in measure.values()) == 1., "closed exact one-dimensional partition")
    return [measure[point] for point in positions]


def cell_volumes(axes, convert):
    for cell in product(*(lengths(axis, convert) for axis in axes)):
        exact, rounded = zip(*cell)
        yield math.prod(exact), F(math.prod(rounded))


def metrics(start, end, convert):
    start_total, end_total = F(0), F(0)
    start_float, end_float = F(0), F(0)
    max_error = F(0)
    owner_zero_scale = None
    for (a, ar), (b, br) in zip(cell_volumes(start, convert), cell_volumes(end, convert)):
        if owner_zero_scale is None:
            owner_zero_scale = max(ar, br)
        start_total += a
        end_total += b
        start_float += ar
        end_float += br
        max_error = max(max_error, abs((br - ar) - (b - a)) / max(ar, br))
    require(start_total == end_total == 1 and owner_zero_scale > 0, "exact periodic product volume closure")
    mismatch = end_float - start_float
    return dict(exact_volume_before=str(start_total), exact_volume_after=str(end_total),
                rounded_volume_before=str(start_float), rounded_volume_after=str(end_float),
                rounded_volume_incompatibility=str(mismatch),
                abs_incompatibility_over_owner_zero_volume=float(abs(mismatch) / owner_zero_scale),
                largest_relative_rounding_difference_in_cell_increment=float(max_error))


def measure(packet):
    inputs = json.loads((packet / "selection.json").read_bytes())
    catalog = (packet / "catalog.txt").read_bytes()
    case = inputs["case"]
    require(sha(catalog) == case["catalog_sha256"] and case["n"] == 32
            and case["mesh"] == "regular" and case["motion"] == "rigid",
            "original regular rigid product catalog")
    owners = list(catalog_rows(catalog, case["n"]))
    velocity = tuple(map(float, velocity_words("rigid", (0., 0., 0.)).split()))
    require(all(v == velocity_words("rigid", p) for _, p, v in owners), "same rigid velocity words")
    axes = tuple(sorted({p[k] for _, p, _ in owners}) for k in range(3))
    require(all(len(axis) == case["n"] for axis in axes)
            and owners[0][1] == tuple(axis[0] for axis in axes), "owner-zero product address")
    cap = END / case["cap_count"]
    t = 0.
    rows = inputs["stages"]
    require(len(rows) == 308, "original 154 complete Heun steps")
    for step in range(1, len(rows) // 2 + 1):
        i = 2 * (step - 1)
        pair = [read_stage(row.encode().split(), step, label, t, cap, END)
                for row, label in zip(rows[i:i+2], (b"predictor", b"corrector"))]
        require(pair[0][:4] == pair[1][:4], "same accepted step in both stages")
        _, t, dt, _ = pair[1][:4]
        axes = tuple([wrapped(x, speed * dt) for x in axis] for axis, speed in zip(axes, velocity))
    proposed = tuple([wrapped(x, speed * cap) for x in axis] for axis, speed in zip(axes, velocity))
    return dict(schema="m2c-c02-rigid-product-volume-replay-v2", original=inputs["original"],
                accepted_steps=len(rows) // 2, accepted_end=t, proposed_dt_at_registered_cap=cap,
                reported_native_residual=inputs["reported_native_residual"],
                native_leading_bits=metrics(axes, proposed, leading_gap),
                nearest_even=metrics(axes, proposed, float))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = measure(args.packet)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
