"""Independently replay rigid product volumes at the GCL stop or through a cap path."""

import argparse
from collections import Counter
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


def catalog(packet):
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
    return inputs, axes, velocity


def measure(packet):
    inputs, axes, velocity = catalog(packet)
    case = inputs["case"]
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


def product_sum(axes, convert, exact_cell):
    """Sum the exported words exactly, grouping identical axis lengths."""
    i = 0 if exact_cell else 1
    measures = [[measure[i] for measure in lengths(axis, convert)] for axis in axes]
    groups = [Counter(axis).items() for axis in measures]
    volume_sum = F(0)
    for cell in product(*groups):
        sizes, counts = zip(*cell)
        volume_sum += F(float(math.prod(sizes))) * math.prod(counts)
    anchor = F(float(math.prod(axis[0] for axis in measures)))
    require(anchor > 0, "positive anchor volume")
    return volume_sum, anchor


def cap_path(packet, cap_count):
    inputs, axes, velocity = catalog(packet)
    cap = END / cap_count
    modes = [
        ("leading_gaps", leading_gap, False),
        ("nearest_even_gaps", float, False),
        ("nearest_even_exact_cell", float, True),
    ]
    history = {label: [] for label, _, _ in modes}
    peaks = dict.fromkeys(history, F(0))
    exceed = dict.fromkeys(history, 0)
    totals = [product_sum(axes, convert, exact) for _, convert, exact in modes]
    require(all(total == 1 for total, _ in totals), "initial product partitions agree")
    stop = F(1e-12)
    t = 0.
    while t < END:
        dt = min(cap, END - t)
        t1 = t + dt
        step = len(history["nearest_even_gaps"]) + 1
        require(t < t1 <= END and step <= cap_count + 1, "represented cap clock")
        axes = tuple([wrapped(x, speed * dt) for x in axis] for axis, speed in zip(axes, velocity))
        after = [product_sum(axes, convert, exact) for _, convert, exact in modes]
        for (label, _, _), (old, v0), (new, v1) in zip(modes, totals, after):
            mismatch = new - old
            scaled = abs(mismatch) / max(v0, v1)
            peaks[label] = max(peaks[label], scaled)
            exceed[label] += scaled > stop
            history[label].append([t1.hex(), str(mismatch), str(max(v0, v1))])
        totals = after
        t = t1
    return dict(schema="m2c-c02-rigid-cap-volume-replay-v1", original=inputs["original"],
                catalog=inputs["case"]["catalog_sha256"], cap_count=cap_count,
                numerical_dt=cap.hex(), end=t.hex(), steps=step, gates_unchanged=True,
                series_fields=["end_time_hex", "exact_sum_of_rounded_cell_volume_increments",
                               "anchor_volume_scale"], series=history,
                max_anchor_scaled_incompatibility={k: float(v) for k, v in peaks.items()},
                steps_above_anchor_gate=exceed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap-path", choices=(512, 1024), type=int,
                        help="geometry-only replay at a registered constant cap and final remainder")
    args = parser.parse_args()
    result = cap_path(args.packet, args.cap_path) if args.cap_path else measure(args.packet)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
