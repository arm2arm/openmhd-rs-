#!/usr/bin/env python3
"""Compare a qualified 64-cubed local vortex against the pinned global and CT endpoints."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile

# Use the C03 review PYTHONPATH plus benchmarks/m2/dual_energy.
from review_vortex import FIXTURE, ct_grid, registered
from review_c03_accuracy import spectrum_l1
from review_c03_fields import difference, statistics
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot

from review_short import endpoint_fields, f, fields


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[1] / "m2/dual_energy/evidence/accelerated-vortex"


def pin(path):
    with path.open("rb") as stream:
        return dict(bytes=path.stat().st_size, sha256=hashlib.file_digest(stream, "sha256").hexdigest())


def snapshot(trace, dest):
    with trace.open("rb") as stream, dest.open("wb") as target:
        for line in stream:
            if line.startswith(b"C03_SNAPSHOT "):
                target.write(line)
                break
        else:
            raise ValueError(f"{trace} has no terminal native snapshot")
        for line in stream:
            target.write(line)
            if line.startswith(b"END_SNAPSHOT "):
                break
        else:
            raise ValueError(f"incomplete native snapshot in {trace}")


def comparisons(left, right, accuracy):
    errors = difference(left, right)
    spectra = [statistics(data, FIXTURE)["resolved_spectrum"]["magnetic_energy_by_shell"]
               for data in (left, right)]
    errors["spectrum"] = spectrum_l1(*spectra, accuracy["comparison_n"])
    limits = dict(accuracy["field_limits"], spectrum=accuracy["magnetic_spectrum_limit"])
    return {k: dict(value=v, limit=limits[k], passed=v <= limits[k]) for k, v in errors.items()}


def endpoint(path, field_scale):
    rows = {}
    with path.open("rb") as stream:
        for line in stream:
            if line.startswith(b"CELL "):
                row = line.split()
                b = fields(row[21:24])
                rho, pressure = fields(row[24:26])
                rows[row[1]] = (f(row[11]), rho, pressure, None, b, f(row[-1]))
    return endpoint_fields(rows, [None, None, None, field_scale], [0., 0., 0.])


def review(local_trace, global_trace, initial, ct_path, motion):
    archived = json.loads((ARCHIVE / (motion + ".json")).read_bytes())
    if pin(global_trace) != archived["trace"] or pin(initial) != archived["initial"]:
        raise ValueError("the global trace and initial export must match the archived C03 pins")
    frozen, limits, reference = registered()
    accuracy = limits["accuracy"][FIXTURE]
    target_n = accuracy["comparison_n"]
    ct, _ = ct_grid(ct_path, frozen, accuracy, reference)
    n = accuracy["candidate_n"]
    original, fixture, frame = c03_origin(initial.read_bytes(), n)
    if fixture != FIXTURE:
        raise ValueError("the initial export is from a different fixture")
    grids, coverage, diagnostics = {}, {}, {}
    with tempfile.TemporaryDirectory() as work:
        for variant, trace in (("local", local_trace), ("global", global_trace)):
            path = Path(work) / variant
            snapshot(trace, path)
            cells, time = unpack_snapshot(path.read_bytes(), n)
            if time != float(frozen["argv_suffix"][0]):
                raise ValueError("trace stops short of the registered vortex endpoint")
            diagnostics[variant] = endpoint(path, 1 / math.sqrt(2 * math.tau))
            grids[variant], coverage[variant] = project(cells, original, n, target_n,
                                                        frame_velocity=frame, time=time)
    stage_limit = limits["every_stage"]
    min_rho = min_p = math.inf
    budget = entropy = projection = injection = raw_energy = 0.
    accepted_steps = mixed = riemann = projections = 0
    with local_trace.open("rb") as stream:
        for raw in stream:
            if raw.startswith(b"LOCAL_MODEL "):
                energy_scale = f(raw.split()[-1])
            elif raw.startswith(b"LOCAL_EVENT "):
                words = raw.split()
                accepted_steps += int(words[4])
                mixed += int(words[11])
                riemann += int(words[13])
                projections += int(words[14])
                _, r, p, injection, res, s, *errors = map(f, words[17:])
                min_rho, min_p = min(min_rho, r), min(min_p, p)
                budget = max(budget, *map(abs, errors))
                raw_energy = max(raw_energy, abs(errors[-1] + injection / energy_scale))
                entropy, projection = max(entropy, abs(s)), max(projection, res)
            elif raw.startswith(b"C03_SNAPSHOT "):
                break
    endpoint_errors = comparisons(grids["local"], grids["global"], accuracy)
    div_limit = limits["divergence"]["limits"][FIXTURE]
    endpoint_checks = {
        variant: dict(
            volume=abs(row["volume"] - 1.) <= stage_limit["terminal_unit_volume"],
            mean=row["normalized_mean_error"] <= stage_limit["normalized_mean_field"],
            divergence=row["dimensionless_divergence_rms"] <= div_limit,
        ) for variant, row in diagnostics.items()
    }
    passed = accepted_steps > 0 and min_rho > 0. and min_p > 0. and (
        max(budget, entropy) <= stage_limit["budget"] and projection <= stage_limit["projection_residual"]
    ) and all(row["passed"] for row in endpoint_errors.values()) and all(endpoint_checks["local"].values())
    return dict(passed=passed, motion=motion, n=n, endpoint=endpoint_errors, coverage=coverage,
                endpoint_diagnostics=diagnostics, endpoint_checks=endpoint_checks,
                local_trace=pin(local_trace), global_trace=archived["trace"],
                ct=dict(local=comparisons(grids["local"], ct, accuracy),
                        global_=comparisons(grids["global"], ct, accuracy)),
                local=dict(syncs=accepted_steps, mixed_faces=mixed, riemann_solves=riemann,
                           projection_calls=projections, projection_residual=projection,
                           min_density=min_rho, min_pressure=min_p, budget=budget,
                           entropy_budget=entropy, raw_energy_budget=raw_energy, injection=injection))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("motion", choices=("fixed", "rigid-rest"))
    for arg in ("local_trace", "global_trace", "initial", "ct", "output"):
        p.add_argument(arg, type=Path)
    args = p.parse_args()
    review_result = review(args.local_trace, args.global_trace, args.initial, args.ct, args.motion)
    args.output.write_text(json.dumps(review_result, indent=2, allow_nan=False) + "\n")
    return 0 if review_result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
