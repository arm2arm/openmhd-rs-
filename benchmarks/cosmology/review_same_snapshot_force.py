"""Compare periodic force samples without advancing the shared particle state."""

import csv
import gzip
import io
import json
import math
from pathlib import Path
import sys

import numpy as np

from review_early_growth import compare_vector
from review_matched_box import csv_particles, pin


def match_position(actual, expected, length):
    if actual.shape != expected.shape or not np.isfinite(actual).all() or np.any((actual < 0) | (actual >= length)):
        raise ValueError("different periodic position inventory or bounds")
    difference = actual - expected
    periodic = difference - length * np.rint(difference / length)
    maximum = float(np.max(np.abs(periodic)))
    if maximum > 4 * np.finfo(np.float64).eps * length:
        raise ValueError("different particle positions for the registered translation")
    return maximum


def force_columns(raw, ids, masses):
    reader = csv.reader(io.StringIO(raw.decode("ascii")))
    if next(reader, None) != ["id", "mass", "x", "y", "z", "gx", "gy", "gz"]:
        raise ValueError("unexpected force CSV columns")
    rows = list(reader)
    if len(rows) != len(ids) or any(len(row) != 8 for row in rows):
        raise ValueError("different force particle row inventory")
    native_ids = np.asarray([int(row[0]) for row in rows], dtype=np.uint64)
    numbers = np.asarray([row[1:] for row in rows], dtype=np.float64)
    if not (np.array_equal(native_ids, ids) and np.array_equal(numbers[:, 0], masses) and np.isfinite(numbers).all()):
        raise ValueError("different original IDs or mass, or nonfinite particle values")
    return numbers[:, 1:4], numbers[:, 4:7]


def reference_force(body, split, plan, targets, ids, positions, units):
    observation = json.loads(body)
    case = observation["case"]
    if (observation["schema"] != "openmhd-c1-ewald-force-v1" or case["split"] != split
            or case["source"] != plan["reference_source"] or case["original"] != plan["initial"]
            or case["protocol_sha256"] != plan["files"]["forces.json"]["sha256"]
            or case["particle_csv"] != plan["csv"] or case["particles"] != len(ids)
            or case["target_indices"] != targets.tolist() or case["tail_limit"] != plan["tail_limit"]
            or observation["g_unit"] != units or not 0 <= observation["tail_bound_normalized"] <= plan["tail_limit"]
            or not math.isfinite(observation["minimum_target_distance"]) or observation["minimum_target_distance"] <= 0):
        raise ValueError("different resolved Ewald reference")
    profile = plan.get("force_profile")
    if profile and observation["minimum_target_distance"] <= (
            profile["softening_spline_radius_multiple"] * profile["softening_comoving_mpc_over_h"]):
        raise ValueError("the point-force reference includes a target inside the spline radius")
    rows = observation["records"]
    result = np.asarray([row["force"] for row in rows])
    if ([row["id"] for row in rows] != ids[targets].tolist()
            or not np.array_equal([row["position"] for row in rows], positions[targets])
            or result.shape != (len(targets), 3) or not np.isfinite(result).all()):
        raise ValueError("different resolved Ewald target particles")
    return result


def native_force(report, packed, selection, plan, initial, ids, masses, positions):
    case = report["case"]
    raw = gzip.decompress(packed)
    if (report["schema"] != "openmhd-c1-pm-force-snapshot-v1" or report["complete"] is not True
            or report["returncode"] != 0 or report["timed_out"] is not False
            or report["output"] != pin(packed) or report["raw"] != pin(raw)
            or case["source"] != plan["capture_source"]
            or case["native_source"] != plan.get("native_source", plan["reference_source"])
            or case.get("force_profile") != plan.get("force_profile")
            or case["initial"] != plan["initial"] or case["csv"] != plan["csv"]
            or case["binary"] != plan["binary"] or case["build"] != plan["build"]
            or case["particles"] != len(ids) or case["selection"] != selection):
        raise ValueError("different complete native force capture")
    profile = plan.get("force_profile")
    switches = []
    if profile:
        flag = {"gaussian-split-v1": "--gaussian-split", "gaussian-split-tsc-v1": "--gaussian-split-tsc"}[profile["name"]]
        switches = [flag, str(profile["softening_comoving_mpc_over_h"])]
    expected_args = [
        "./cosmology-box", "--threads", str(selection["resources"]["cpus"]), *switches,
        "--initial-forces", "initial.csv", str(initial["box_length"]), str(selection["side"]),
        *(str(initial[key]) for key in ("omega_m", "hubble_today", "gravitational_constant", "scale_factor")),
        *(str(value) for value in selection["offset"]),
    ]
    if report["argv"] != expected_args:
        raise ValueError("different native force command")
    length = initial["box_length"]
    shift = (length / selection["side"]) * np.asarray(selection["offset"])
    actual, forces = force_columns(raw, ids, masses)
    return forces, match_position(actual, (positions + shift) % length, length)


def review(root):
    plan = json.loads((root / "review-input.json").read_bytes())
    if plan["schema"] != "openmhd-c1-force-review-input-v1":
        raise ValueError("unexpected same-snapshot review protocol")
    bodies = {name: (root / name).read_bytes() for name in plan["files"]}
    if {name: pin(data) for name, data in bodies.items()} != plan["files"]:
        raise ValueError("different original same-snapshot payloads")
    protocol = json.loads(bodies["forces.json"])
    initial = json.loads(bodies["initial.json"])["import"]
    particle_csv = gzip.decompress(bodies["particles.csv.gz"])
    ids, masses, positions = csv_particles(particle_csv)
    if (protocol["schema"] != "openmhd-c1-same-snapshot-forces-v1" or protocol["milestone_qualification"] is not False
            or plan["tail_limit"] != protocol["reference_tail_in_gm_over_l2"]
            or pin(particle_csv) != plan["csv"] or pin(particle_csv) != initial["output"]
            or len(ids) != 32**3 or np.any(ids[1:] <= ids[:-1])
            or not np.isfinite(masses).all() or np.any(masses <= 0.)):
        raise ValueError("different frozen initial particle inventory")
    header = initial["header"]
    match_position(positions, positions, header["box_length"])
    mass = math.fsum(masses)
    weights = masses / mass
    units = header["gravitational_constant"] * mass / header["box_length"]**2
    targets = protocol["first_sorted_index"] + protocol["sorted_index_stride"] * np.arange(protocol["targets"])
    prior, refined = protocol["reference"]
    references = [reference_force(bodies[entry["name"] + ".json"], entry, plan, targets, ids, positions, units)
                  for entry in (prior, refined)]
    sample_weights = masses[targets] / math.fsum(masses[targets])
    reference_pair = compare_vector(*references, sample_weights)
    limit = protocol["reference_pair_relative_rms_limit"]
    reference_passed = reference_pair["relative_residual"] is not None and reference_pair["relative_residual"] <= limit

    grids, origins = {}, {}
    for side in protocol["sides"]:
        forces, offsets = {}, {}
        for phase, offset in protocol["shifts_in_cell_widths"].items():
            label = f"{side}-{phase}"
            selection = dict(side=side, phase=phase, offset=offset, resources=protocol["pm_resources"])
            forces[phase], offsets[phase] = native_force(json.loads(bodies[label + ".json"]), bodies[label + ".gz"],
                                                       selection, plan, header, ids, masses, positions)
        origin = origins[side] = forces["origin"]
        whole = compare_vector(forces["whole"], origin, weights)
        half = compare_vector(forces["half"], origin, weights)
        phased = {"origin": origin, "half": forces["half"], "two_phase_mean": .5 * (forces["half"] + origin)}
        whole_passed = (whole["relative_residual"] is not None
                        and whole["relative_residual"] <= protocol["whole_cell_shift_relative_rms_limit"])
        grids[str(side)] = dict(periodic_position_max_error=offsets, whole_cell=whole, half_cell=half,
                               whole_cell_passed=whole_passed,
                               relative_net_force={name: (weights @ value / units).tolist() for name, value in forces.items()},
                               ewald={name: compare_vector(value[targets], references[-1], sample_weights)
                                      for name, value in phased.items()})
    coarse, fine = protocol["sides"]
    mesh_change = compare_vector(origins[coarse], origins[fine], weights)
    report = dict(schema="openmhd-c1-same-snapshot-force-review-v1", input=plan, particles=len(ids),
                  targets=len(targets), reference=reference_pair, reference_passed=reference_passed, grids=grids,
                  mesh_change=mesh_change,
                  controls_passed=reference_passed and all(g["whole_cell_passed"] for g in grids.values()),
                  milestone_qualification=False)
    if plan.get("force_profile") is not None:
        candidate = json.loads(bodies["candidate.json"])
        if (candidate["schema"] != "openmhd-c1-gaussian-split-validation-v1"
                or candidate["force_profile"] != plan["force_profile"]):
            raise ValueError("different registered candidate force limits")
        checks = dict(controls=report["controls_passed"],
                      grid_pair=mesh_change["relative_residual"] <= candidate["max_grid_pair_relative_rms"])
        for side, grid in grids.items():
            checks[side + "-half-cell"] = grid["half_cell"]["relative_residual"] <= candidate["max_half_cell_shift_relative_rms"]
            for phase in ("origin", "half"):
                checks[side + "-ewald-" + phase] = (
                    grid["ewald"][phase]["relative_residual"] <= candidate["max_relative_rms_on_each_ewald_sample"])
        report["candidate"] = dict(checks=checks, passed=all(checks.values()))
    return report


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    result = review(root)
    with output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
