#!/usr/bin/env python3
"""Check that the frozen C03 limits equal the registered sources they were taken from.

The freeze adds no new number. Every limit in freeze_v1.json is either recomputed
here from the pinned CT reference-uncertainty registration or compared with the
constant in the reviewer that already enforces it. Run from any directory:

    python3 benchmarks/m2/c03/check_freeze.py
"""

import ast
import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FREEZE = ROOT / "benchmarks/m2/c03/freeze_v1.json"
BLAST, VORTEX, ADVECTION = "periodic-blast-v1", "periodic-orszag-tang-v1", "c03-field-advection-v1"
FIELDS = {"dens", "mom1", "mom2", "mom3", "Etot", "press", "Bcc1", "Bcc2", "Bcc3",
          "magnetic_energy", "gas_energy", "magnetic_vector"}


def require(condition, message):
    if not condition:
        raise SystemExit(f"C03 freeze check failed: {message}")


def constants(relative, *names):
    """Read top-level literal assignments without importing the reviewer."""
    tree = ast.parse((ROOT / relative).read_text(), relative)
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in names:
                found[node.targets[0].id] = ast.literal_eval(node.value)
    require(set(found) == set(names), f"{relative} defines {sorted(names)}")
    return found


def check_reference(freeze):
    pin = freeze["reference_accuracy"]
    data = (ROOT / pin["path"]).read_bytes()
    require(hashlib.sha256(data).hexdigest() == pin["sha256"], "pinned CT reference-uncertainty registration")
    reference = json.loads(data)
    require(reference["schema"] == "openmhd-c03-ct-comparison-envelope-v1"
            and reference["candidate_n"] == 64 and reference["comparison_n"] == 16
            and reference["ct_levels"] == [32, 64, 128], "registered 64^3 candidate and 16^3 comparison grid")
    accuracy = freeze["limits"]["accuracy"]
    for fixture in (BLAST, VORTEX):
        row, frozen = reference["fixtures"][fixture], accuracy[fixture]
        spatial, temporal = row["spatial_l1"]["64_to_128"], row["half_cfl_l1"]
        require(set(spatial) == set(temporal) == FIELDS == set(frozen["field_limits"]), f"{fixture} fields")
        for name in FIELDS:
            require(frozen["field_limits"][name] == spatial[name] + temporal[name],
                    f"{fixture} {name} limit equals spatial plus half-CFL difference")
        require(frozen["magnetic_spectrum_limit"] == row["spatial_spectral_l1"] + row["half_cfl_spectral_l1"],
                f"{fixture} spectrum limit")
        require(frozen["time"] == row["time"] and frozen["candidate_n"] == 64
                and frozen["comparison_n"] == 16 and frozen["ct_levels"] == [32, 64, 128],
                f"{fixture} registered time and grids")
    inversion = reference["fixtures"][BLAST]["finest_inversion_l1"]
    blast = accuracy[BLAST]
    require(set(blast["central_inversion_limits"]) == FIELDS
            and all(blast["central_inversion_limits"][k] == inversion[k] + blast["field_limits"][k]
                    for k in FIELDS), "blast inversion limit equals CT residual plus field allowance")
    require("central_inversion_limits" not in accuracy[VORTEX], "no vortex symmetry limit was invented")


def check_physical(freeze):
    stage = freeze["limits"]["every_stage"]
    initial = constants("benchmarks/m2/alfven/review_initial.py", "BUDGET_LIMIT", "MEAN_LIMIT", "LOCAL_LIMIT")
    stitch = constants("benchmarks/m2/c03/stitch_segments.py", "GCL_LIMIT", "PROJECTION_LIMIT",
                       "MOTION_PARAMETERS")
    require(stage["budget"] == initial["BUDGET_LIMIT"] == 1e-10, "budget limit")
    require(stage["normalized_mean_field"] == initial["MEAN_LIMIT"] == 1e-9, "mean-field limit")
    require(stage["gcl"] == stage["terminal_unit_volume"] == stitch["GCL_LIMIT"] == 1e-12, "GCL limit")
    require(stage["projection_residual"] == stitch["PROJECTION_LIMIT"] == 1e-9, "projection residual limit")
    require(stage["positivity"] == "density > 0 and pressure > 0", "strict positivity")
    motions = freeze["scope"]["motions"]
    require(tuple(motions["rigid"]["generator_velocity"]) == stitch["MOTION_PARAMETERS"]["rigid"]
            and tuple(motions["fixed"]["generator_velocity"]) == stitch["MOTION_PARAMETERS"]["fixed"],
            "registered C03 driver motions")

    boost = freeze["limits"]["boost"]
    review = constants("benchmarks/m2/alfven/review_boost.py", "BOOST_LIMIT")
    require(boost["geometry"] == initial["LOCAL_LIMIT"], "boost geometry tolerance")
    require(boost["limits"] == {BLAST: review["BOOST_LIMIT"], VORTEX: review["BOOST_LIMIT"],
                                f"{ADVECTION}:sphere": review["BOOST_LIMIT"], f"{ADVECTION}:tube_z": 1e-3},
            "boost limits")
    require(motions["boost"]["velocities"] == [[2, -1, 0.5], [10, 7, -3]], "B01 boost velocities")

    spec = (ROOT / "docs/galaxy/MESH_3D_SPEC.md").read_text()
    for text in ("wave/shock boost `1e-8`", "loop\nboost `.001`", "vortex divergence `.1`",
                 "mean-field `1e-9`", "budget `1e-10`"):
        require(text in spec, f"MESH_3D_SPEC still registers {text!r}")
    divergence = freeze["limits"]["divergence"]
    require(divergence["limits"] == {VORTEX: 0.1, BLAST: 0.1}, "divergence limits reuse the M1 vortex value")

    trend = (ROOT / "benchmarks/m2/advection/compact_diagnostics.py").read_text()
    require('orders[0] >= 1.8 if kind == "sphere" else all(decreases)' in trend, "F02 ladder rule")


def check_scope(freeze):
    scope = freeze["scope"]
    require(scope["id"] == "openmhd-c03-regular-fixed-rigid-projected-initial-v1", "C03 scope name")
    close = json.loads((ROOT / scope["builds_on"]["record"]).read_text())
    c02 = close["gates"]["C02"]
    require(c02["qualification"] == scope["builds_on"]["id"]
            == "openmhd-c02-regular-fixed-rigid-projected-initial-v1", "scoped C02 qualification")
    executable = freeze["configuration"]["c02_executable"]
    status = (ROOT / "docs/galaxy/M2C_GATE_STATUS.md").read_text()
    require(executable["source"][:8] in status and executable["binary_sha256"][:8] in status,
            "the C02 scope's executable")
    require(freeze["configuration"]["profile"] == "compact-cell-averages-projected-initial-v1", "profile")


def check_matrix(freeze):
    timestep = freeze["configuration"]["timestep"]
    caps = timestep["cap_per_axis"]
    require(timestep["binding_cap_required"] and timestep["minimum_cfl_to_dt_margin"] >= 1.25,
            "binding timestep cap")
    ids = set()
    for row in freeze["matrix"]:
        require(row["id"] not in ids, f"unique run {row['id']}")
        ids.add(row["id"])
        require(row["cap_count"] == row["estimated_steps"] == caps[row["fixture"]] * row["n"],
                f"{row['id']} cap count")
        require(row["end_time"] == freeze["fixtures"][row["fixture"]]["end_time"], f"{row['id']} end time")
        require(math.isclose(row["estimated_node_hours"],
                             row["estimated_wall_hours"] * row["threads"] / freeze["totals"]["cores_per_node"],
                             rel_tol=0, abs_tol=2e-3), f"{row['id']} node-hours")
        if row["role"] == "boost":
            base = row["id"].rsplit("-boost-", 1)[0] + "-fixed"
            require(base in ids, f"{row['id']} has its fixed base run")
    for fixture in (BLAST, VORTEX):
        for motion in ("fixed", "rigid"):
            tag = "blast" if fixture == BLAST else "vortex"
            require(f"{tag}-n64-{motion}" in ids, f"{fixture} 64^3 {motion} accuracy run")
    for field in ("sphere", "tube_z"):
        for motion in ("fixed", "rigid"):
            require(all(f"advection-{field}-n{n}-{motion}" in ids for n in (8, 16, 32)),
                    f"{field} {motion} ladder")


def main():
    freeze = json.loads(FREEZE.read_text())
    require(freeze["schema"] == "openmhd-c03-scoped-freeze-v1", "freeze schema")
    check_reference(freeze)
    check_physical(freeze)
    check_scope(freeze)
    check_matrix(freeze)
    print(f"C03 freeze consistent: {len(freeze['matrix'])} runs, "
          f"{freeze['totals']['all_runs']['node_hours']} estimated node-hours, no new threshold")


if __name__ == "__main__":
    sys.exit(main())
