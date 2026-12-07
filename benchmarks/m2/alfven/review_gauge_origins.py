"""Audit both S9 origin updates on the original product-grid gauge cohort."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from reduce_nonconstant_gauge import CASES, END, INTERVALS_PER_PLANE, case_name, require


UNIT_ROUNDOFF = 2 ** -53


def canonical_origin(origin):
    return all(0 <= coordinate < 1 for coordinate in origin[:3]) and all(
        turns.is_integer() for turns in origin[3:])


def origin_steps(rows, n, final_origin):
    steps = INTERVALS_PER_PLANE * n
    require(len(rows) == steps, "one origin record per accepted Heun interval")
    dt = END / steps
    operations = (n**3 + 16) * UNIT_ROUNDOFF
    gamma = operations / (1 - operations)
    previous = (0.,) * 6
    maximum_residual = [0., 0.]
    maximum_budget_fraction = [0., 0.]
    for step, row in enumerate(rows):
        require(len(row) == 31 and row[0] == step and all(map(math.isfinite, row)),
                "finite typed origin record in step order")
        old, predictor, final = row[1:7], row[7:13], row[13:19]
        require(old == previous and all(map(canonical_origin, (old, predictor, final))),
                "wrapped origin lineage from the zero origin")
        old_bulk, old_absolute = row[19:22], row[22:25]
        predicted_bulk, predicted_absolute = row[25:28], row[28:31]
        require(all(abs(value) <= magnitude for bulk, absolute in (
                    (old_bulk, old_absolute), (predicted_bulk, predicted_absolute))
                    for value, magnitude in zip(bulk, absolute)),
                "signed volume means bounded by the absolute means")
        heun = tuple(math.fsum((a, b)) * 0.5 for a, b in zip(old_bulk, predicted_bulk))
        heun_absolute = tuple(math.fsum((a, b)) * 0.5 for a, b in zip(old_absolute, predicted_absolute))
        for stage, position, velocity, absolute in (
                (0, predictor, old_bulk, old_absolute), (1, final, heun, heun_absolute)):
            for k, (speed, magnitude) in enumerate(zip(velocity, absolute)):
                expected = dt * speed
                require(abs(expected) < 1., "one-box origin shift in each accepted interval")
                error = abs(math.fsum((position[k], -old[k], position[k+3], -old[k+3], -expected)))
                # Bound two independently rounded means and the wrapped update.
                budget = 4 * gamma * dt * magnitude + 8 * UNIT_ROUNDOFF * max(1., abs(expected))
                require(error <= budget, "S9 auxiliary-origin quadrature exceeds the roundoff bound")
                maximum_residual[stage] = max(maximum_residual[stage], error)
                maximum_budget_fraction[stage] = max(maximum_budget_fraction[stage], error / budget)
        previous = final
    require(previous == final_origin, "the last committed origin matches the terminal gauge receipt")
    return dict(steps=steps, maximum_residual=maximum_residual, maximum_budget_fraction=maximum_budget_fraction)


def paired_data(path, original, audited):
    origin_rows = []
    full_hash, full_bytes = hashlib.sha256(), 0
    original_hash, original_bytes = hashlib.sha256(), 0
    with path.open("rb") as stream:
        for line in stream:
            full_hash.update(line)
            full_bytes += len(line)
            if line.startswith(b"ORIGIN "):
                origin_rows.append(tuple(map(float, line.split()[1:])))
            else:
                original_hash.update(line)
                original_bytes += len(line)
    require(audited == dict(bytes=full_bytes, sha256=full_hash.hexdigest())
            and original == dict(bytes=original_bytes, sha256=original_hash.hexdigest()),
            "byte-identical original native trace after removing only the origin observations")
    return origin_rows


def main(cases, previous, output):
    original = json.loads(previous.read_bytes())
    require(original["schema"] == "m2c-nonconstant-gauge-product-frame-diagnostics-v1"
            and original["physical_passed"] and original["field_passed"]
            and not original["exact_frame_passed"] and not original["passed"],
            "original field and physical evidence with the exact-frame verdict retained")
    measured = {}
    for motion, n in CASES:
        summary = original["cases"][f"{motion}-n{n}"]
        require(summary["gauge"]["auxiliary_frame"]["constant_offset_equal"],
                "the original exact constant gauge offset")
        for field, retained in zip(("control", "gradient"), summary["native"]):
            name = case_name(motion, n, field)
            folder = cases / name
            receipt = json.loads((folder / "native.json").read_bytes())
            require(receipt["case"] == retained["case"] == [motion, n, field] and receipt["returncode"] == 0
                    and receipt["args"] == retained["args"] + ["--origin-audit"],
                    "the identical registered gauge case with an origin observation")
            rows = paired_data(folder / "stdout.raw", retained["stdout"], receipt["stdout"])
            frame = summary["gauge"]["auxiliary_frame"][field]
            final_origin = tuple(frame["position"] + frame["winding"])
            measured[name] = dict(origin=origin_steps(rows, n, final_origin),
                                  interpretation="S9 volume-weighted origin", native=receipt)
    with output.open("x") as stream:
        json.dump(dict(schema="m2c-nonconstant-gauge-product-s9-origins-v1", passed=True,
                       original_exact_frame_passed=False, cases=measured),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    main(args.cases, args.previous, args.output)
