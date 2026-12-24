#!/usr/bin/env python3
"""Replay committed evidence that needs NumPy and SciPy.

Each entry runs a documented command of a results page without compiled
programs or network access, in its own process. An entry with an expected file
compares its output with it. Numbers in JSON may differ by rounding, a relative
1e-12 or an absolute 1e-14. {out} is a file the command writes and {tmp} a
folder with its unpacked archives. {old} is a copy of the folder of a script
that checks its neighbours, with the files changed since as they were then.

Without names it runs all but the BITWISE entries. Those compare single bits
with the original measurement. They need its versions, Python 3.9.25, NumPy
1.26.4 and SciPy 1.11.3, and an x86-64 processor with AVX-512, and are skipped
on other processors. The remaining entries need Python 3.10 or later.

usage: replay_archives.py [--list | --bitwise | NAME...]
"""

import gzip
import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M2, M4 = "benchmarks/m2", "benchmarks/m4"
TRACE, WITNESS = f"{M2}/irregular-joint-trace", f"{M2}/irregular-feasibility"
NONLINEAR, SCREENED = f"{M2}/irregular-nonlinear", f"{M2}/irregular-screened"
AXIAL, QUINTIC = f"{M2}/irregular-components", f"{M2}/quintic-direction"
QUARTIC, VOLUME = f"{M2}/irregular-quartic", f"{M4}/adaptation/volume"
BUDGET, EDGE = f"{M2}/irregular-divergence-budget", f"{M2}/irregular-edge-flux"
FIELDS = ("reana", QUARTIC, f"{M2}/irregular-quartic-fields", f"{M2}/alfven", EDGE, f"{EDGE}/accuracy", f"{M2}/quintic-stokes")
PATHS = ("reana", TRACE, WITNESS, NONLINEAR, SCREENED)
CONTACT = "tests/reference/m4_contact_gravity/6f7901a721"
GALAXY, EVENTS = "docs/galaxy/results", "tests/reference/m2_transient_face"
ADAPT, OWNERS = f"{M4}/adaptation", "tests/reference/m4_adaptation"
CURL, TEMPORAL = f"{GALAXY}/m2c_moving/shared-face", f"{GALAXY}/m2c_temporal/5bb4df82c0"
PAIRS = "benchmarks/cosmology/treepm/pair-response/spacing-50"
CLOUD = "benchmarks/gravity/gas-blob-moving-100"
FALL = f"{CLOUD}/evidence/20261211-one-tff"
WAVES, MOVERS = "tests/reference/m2c_oblique_wave", "tests/reference/m3_moving_owners"
MOVED, REFINE = f"{M4}/moving-bins/owners", f"{VOLUME}/work/flux/refine"
REUSE = "tests/reference/m1_pressure_campaign/reuse"


def galaxy(page, script, *words, expected):
    return f"docs/galaxy/{page}.md", (), [f"scripts/{script}.py", *words, "{out}"], f"{GALAXY}/{expected}"


# Page (in benchmarks unless it starts with docs), extra module folders, command, expected output, archives to unpack.
CASES = {
    "moving-modes-test": ("m2/alfven/moving_modes/README.md", (), [f"{M2}/alfven/moving_modes/test_measure.py"], None),
    "moving-modes": ("m2/alfven/moving_modes/README.md", (), [f"{M2}/alfven/moving_modes/measure.py"], None),
    "centroid-fit-test": ("m2/alfven/centroid_fit/README.md", (f"{M2}/alfven",), [f"{M2}/alfven/centroid_fit/test_centroid.py"], None),
    "centroid-fit": (
        "m2/alfven/centroid_fit/README.md", (f"{M2}/alfven",), [f"{M2}/alfven/centroid_fit/centroid.py"],
        f"{M2}/alfven/centroid_fit/result.json"),
    "opening-factors-test": ("m2/alfven/opening_factors/README.md", (f"{M2}/alfven",), [f"{M2}/alfven/opening_factors/test_factor.py"], None),
    "opening-factors": (
        "m2/alfven/opening_factors/README.md", (f"{M2}/alfven",), [f"{M2}/alfven/opening_factors/factor.py"],
        f"{M2}/alfven/opening_factors/result.json"),
    "moving-increments-test": (
        "m2/alfven/moving_increments/README.md", (), [f"{M2}/alfven/moving_increments/test_increments.py"], None),
    "advective-test": ("m2/alfven/moving_increments/README.md", (), [f"{M2}/alfven/cleaning/test_advective.py"], None),
    "advective-archive": ("m2/alfven/moving_increments/README.md", (), [f"{M2}/alfven/cleaning/test_advective_archive.py"], None),
    "joint-trace-test": ("m2/irregular-joint-trace/README.md", ("reana",), [f"{TRACE}/test_joint.py"], None),
    "joint-review-test": ("m2/irregular-joint-trace/README.md", ("reana",), [f"{TRACE}/test_review.py"], None),
    "joint-trace": (
        "m2/irregular-joint-trace/README.md", ("reana",), [f"{TRACE}/review.py", f"{TRACE}/observations.tar.gz"],
        f"{TRACE}/review.json"),
    "pair-response": (
        "cosmology/treepm/pair-response/spacing-50/README.md", (), [f"{PAIRS}/check.py"], f"{PAIRS}/report.json"),
    "divergence-consistency": (
        "m2/divergence-consistency/README.md",
        ("reana", QUARTIC, f"{M2}/irregular-quartic-fields", f"{M2}/alfven", f"{M2}/quintic-stokes"),
        [f"{M2}/divergence-consistency/test_criterion.py"], None),
    "irregular-bound": ("m2/irregular-bound/README.md", ("reana",), [f"{M2}/irregular-bound/test_dual.py"], None),
    "irregular-moments": ("m2/irregular-quartic/README.md", ("reana",), [f"{QUARTIC}/test_moments.py"], None),
    "irregular-evidence": ("m2/irregular-quartic/README.md", (), [f"{QUARTIC}/check_evidence.py"], None),
    **{
        Path(test).stem.replace("_", "-"): (page, PATHS, [f"{test}.py"], None)
        for page, test in (
            ("m2/irregular-feasibility/README.md", f"{TRACE}/test_joint"),
            ("m2/irregular-feasibility/README.md", f"{TRACE}/test_review"),
            ("m2/irregular-feasibility/README.md", f"{WITNESS}/test_feasibility"),
            ("m2/irregular-nonlinear/README.md", f"{NONLINEAR}/test_nonlinear"),
            ("m2/irregular-screened/README.md", f"{SCREENED}/test_screen"),
            ("m2/irregular-screened/PREDICTION.md", f"{SCREENED}/test_prediction"),
            ("m2/irregular-components/README.md", f"{AXIAL}/test_audit"),
            ("m2/irregular-components/AXIAL.md", f"{AXIAL}/test_axial"),
            ("m2/quintic-direction/README.md", f"{QUINTIC}/test_direction"),
        )
    },
    "witness": ("m2/irregular-feasibility/README.md", PATHS, [f"{WITNESS}/verify_witness.py", WITNESS], f"{WITNESS}/review.json"),
    "nonlinear": ("m2/irregular-nonlinear/README.md", PATHS, [f"{NONLINEAR}/verify_nonlinear.py", NONLINEAR], f"{NONLINEAR}/review.json"),
    "screened": ("m2/irregular-screened/README.md", PATHS, [f"{SCREENED}/attribute.py"], f"{SCREENED}/attribution.json"),
    "prediction": ("m2/irregular-screened/PREDICTION.md", PATHS, [f"{SCREENED}/score_prediction.py", f"{SCREENED}/predictions.tar.gz"], None),
    "axial": ("m2/irregular-components/AXIAL.md", PATHS, [f"{AXIAL}/axial.py", "--replay", f"{AXIAL}/axial"], f"{AXIAL}/axial/audit.json"),
    "planar-motion": ("m2/planar-motion/README.md", (), [f"{M2}/planar-motion/replay.py", "tests/reference/m2_planar_motion/184ffe86d0"], None),
    "trace-step": ("m2/irregular-curl/README.md", ("reana",), [f"{M2}/irregular-curl/test_trace_step.py"], None),
    "curl-profiles-test": ("m2/irregular-curl/README.md", ("reana",), [f"{M2}/irregular-curl/test_review.py"], None),
    "curl-profiles": (
        "m2/irregular-curl/README.md", ("reana",),
        [f"{M2}/irregular-curl/review.py", f"{M2}/irregular-curl/observations.tar.gz"], f"{M2}/irregular-curl/review.json"),
    "divergence-budget-test": ("m2/irregular-divergence-budget/README.md", ("reana",), [f"{BUDGET}/test_budget.py"], None),
    "divergence-budget": (
        "m2/irregular-divergence-budget/README.md", ("reana",), [f"{BUDGET}/budget.py"], f"{BUDGET}/result.json"),
    "quartic-fields-test": ("m2/irregular-quartic-fields/README.md", FIELDS, [f"{M2}/irregular-quartic-fields/test_fields.py"], None),
    "quartic-fields": (
        "m2/irregular-quartic-fields/README.md", FIELDS,
        [f"{M2}/irregular-quartic-fields/review.py", f"{M2}/irregular-quartic-fields/observations.tar.gz", "{out}"],
        f"{M2}/irregular-quartic-fields/review.json"),
    "quintic-stokes-test": ("m2/quintic-stokes/README.md", FIELDS, [f"{M2}/quintic-stokes/test_quintic.py"], None),
    "quintic-attribution": ("m2/quintic-stokes/README.md", FIELDS, [f"{M2}/quintic-stokes/test_attribution.py"], None),
    "quintic-stokes": ("m2/quintic-stokes/README.md", FIELDS, [f"{M2}/quintic-stokes/verify.py"], None),
    "moving-cubic-test": ("m2/alfven/moving_cubic/README.md", FIELDS, [f"{M2}/alfven/moving_cubic/test_cubic.py"], None),
    "edge-flux-test": ("m2/irregular-edge-flux/README.md", FIELDS, [f"{EDGE}/test_flux.py"], None),
    "edge-flux": ("m2/irregular-edge-flux/README.md", FIELDS, [f"{EDGE}/flux.py", f"{EDGE}/observed"], f"{EDGE}/observed/verdict.json"),
    "edge-accuracy-test": ("m2/irregular-edge-flux/accuracy/README.md", FIELDS, [f"{EDGE}/accuracy/test_accuracy.py"], None),
    "edge-accuracy": (
        "m2/irregular-edge-flux/accuracy/README.md", FIELDS,
        [f"{EDGE}/accuracy/accuracy.py", f"{EDGE}/accuracy/observed"], f"{EDGE}/accuracy/observed/verdict.json"),
    "volume-contact": ("m4/adaptation/volume/CONTACT.md", (), [f"{VOLUME}/verify_contact.py"], None),
    "volume-grid": ("m4/adaptation/volume/grid/README.md", (), [f"{VOLUME}/grid/check_grid.py", "--workers", "4"], None),
    "volume-continuity": ("m4/adaptation/volume/grid/README.md", (), [f"{VOLUME}/grid/continuity.py", "--workers", "4"], None),
    "volume-work": ("m4/adaptation/volume/work/README.md", (), [f"{VOLUME}/work/replay.py", "--workers", "4"], None),
    "pair-work": ("m4/adaptation/volume/work/PAIR_RESULTS.md", (), [f"{VOLUME}/work/pair_work.py"], None),
    "pair-phase": ("m4/adaptation/volume/work/PAIR_RESULTS.md", (), [f"{VOLUME}/work/phase.py"], None),
    "moving-bins-test": ("m4/moving-bins/RESULTS.md", (), [f"{M4}/moving-bins/test_mean.py"], None),
    "moving-bins": ("m4/moving-bins/RESULTS.md", (), [f"{M4}/moving-bins/replay.py"], None),
    "topology-clocks": ("m4/topology-clocks/RESULTS.md", (), [f"{M4}/topology-clocks/verify_archive.py"], None),
    "contact-gravity": ("m4/topology-clocks/GRAVITY.md", (), [f"{M4}/topology-clocks/verify_gravity.py", CONTACT], None),
    "contact-work": ("m4/topology-clocks/GRAVITY.md", (), [f"{M4}/topology-clocks/pm_work.py", f"{CONTACT}/traces.json.gz"], None),
    "adaptation-gravity": ("m4/adaptation/GRAVITY.md", (), [f"{ADAPT}/verify_gravity.py", f"{OWNERS}/d32b132d95"], None),
    "adaptation-builds": (
        "m4/adaptation/GRAVITY.md", (),
        [f"{ADAPT}/verify_gravity.py", "--compare", f"{OWNERS}/7f11da428d", f"{OWNERS}/779654b2bd"], None),
    "adaptation-mpi": ("m4/adaptation/GRAVITY.md", (), [f"{ADAPT}/verify_mpi.py", f"{OWNERS}/779654b2bd"], None),
    "transient-area": (
        "m2/events/AREA.md", (), [f"{M2}/events/review_area.py", f"{EVENTS}_area", EVENTS, "{out}"], f"{EVENTS}_area/family.json"),
    "kinetic-circuit": (
        "m2/events/CIRCUITS.md", (),
        [f"{M2}/events/review_circuit.py", "tests/reference/m2_kinetic_circuits/afda062c3f", EVENTS, "{out}"],
        "tests/reference/m2_kinetic_circuits/afda062c3f/summary.json"),
    "moving-cloud": (
        "gravity/gas-blob-moving-100/ONE_TFF.md", (),
        [f"{CLOUD}/check_one_tff.py", "--preflight", "{tmp}/build/preflight.txt", "--replay-dir", FALL,
         "{tmp}/gravity/stdout.txt", "{tmp}/control/stdout.txt"],
        f"{FALL}/verdict.json", [f"{FALL}/{name}.txt.gz" for name in ("build/preflight", "gravity/stdout", "control/stdout")]),
    "tessellation": galaxy(
        "DYNAMIC_TESSELLATION_3D", "review_dynamic_tessellation3", f"{GALAXY}/dynamic_tessellation3/measurements.tar.gz",
        expected="dynamic_tessellation3/summary.json"),
    "static-closure": (
        "docs/galaxy/M2B_STATIC_OPERATORS.md", (), ["scripts/review_m2b_closure.py", "verify", "{tmp}", "{out}"],
        f"{GALAXY}/m2b_closure/summary.json", [f"{GALAXY}/m2b_closure/*.tar.gz"]),
    "static-operators": (
        "docs/galaxy/M2B_STATIC_OPERATORS.md", (),
        ["scripts/summarize_m2b_operators.py", "{tmp}/o01-gate.json", "{tmp}/O02", "{tmp}/O03", "{out}", "--polynomial-outputs", "{tmp}"],
        f"{GALAXY}/m2b_operators/summary.json", [f"{GALAXY}/m2b_operators/workflow-outputs.tar.gz"]),
    "centroid-rates": galaxy(
        "M2C_CENTROID_RATES", "review_m2c_centroid", f"{GALAXY}/m2c_centroid/measurements.tar.gz", expected="m2c_centroid/summary.json"),
    "shared-face": galaxy("M2C_MOVING_CURL_RESULTS", "review_m2c_shared_face", CURL, expected="m2c_moving/shared-face/summary.json"),
    "unequal-wave": galaxy(
        "M2C_MOVING_CURL_RESULTS", "review_m2c_shared_face_mixed", f"{CURL}/mixed-cube.tar.gz",
        expected="m2c_moving/shared-face/mixed-cube.json"),
    "cubic-roundoff": galaxy(
        "M2C_MOVING_CURL_RESULTS", "review_m2c_cubic_roundoff", CURL, f"{CURL}/cubic-v2/measurements.tar.gz",
        expected="m2c_moving/shared-face/cubic-v2/summary.json"),
    "face-motion": galaxy(
        "M2C_MOVING_CURL_RESULTS", "review_m2c_shared_motion", f"{GALAXY}/m2c_moving/face-motion-detailed.tar.gz",
        expected="m2c_moving/face-motion.json"),
    "smooth-restart": galaxy(
        "M2C_SMOOTH_RESTART", "review_m2c_restart", f"{GALAXY}/m2c_smooth_restart/measurements.tar.gz",
        expected="m2c_smooth_restart/summary.json"),
    **{
        name: galaxy(page, "review_m2c_spatial_ladder", "--published", f"{GALAXY}/{data}", expected=f"{data}/summary.json")
        for name, page, data in (
            ("spatial-ladder", "M2C_SPATIAL_REFINEMENT", "m2c_spatial/04013e0b2e"),
            ("stationary-helix", "M2C_STATIONARY_HELIX", "m2c_stationary/9a77e38fee"),
        )
    },
    **{
        f"temporal-{field}-{planes}": galaxy(
            "M2C_TEMPORAL_REFERENCE", "review_m2c_temporal", f"{TEMPORAL}/{field}-{planes}.tar.gz", field, planes,
            expected=f"m2c_temporal/5bb4df82c0/{field}-{planes}.json")
        for field in ("advection", "stationary") for planes in "46"
    },
    "temporal-endpoint": (
        "docs/galaxy/M2C_TEMPORAL_REFERENCE.md", (),
        ["scripts/review_m2c_endpoint_control.py", f"{TEMPORAL}/advection-6.tar.gz",
         f"{GALAXY}/m2c_temporal/9d1c92a4f8/advection-6.tar.gz", "advection", "6", "{out}"], None),
    "cloud-pilot": (
        "gravity/evrard-audit/README.md", (), ["benchmarks/gravity/evrard-audit/pilot_profile.py"],
        "tests/reference/evrard_pilot/profile.json"),
    "flux-control": ("m2/c03/HLLD_CONTROL.md", (), [f"{M2}/c03/check_hlld.py"], "tests/reference/m2_hlld_control/verdict.json"),
    "force-gradient": (
        "docs/galaxy/G1_FORCE_GRADIENT.md", (),
        ["scripts/review_gravity_gradient.py", f"{GALAXY}/g1_gradient_20261126/evidence.tar.gz", "--output", "{out}"],
        f"{GALAXY}/g1_gradient_20261126/summary.json"),
    "smooth-step": (
        "docs/galaxy/M2C_SMOOTH_STEP.md", (),
        ["{old}/review_m2c_smooth_step.py", f"{GALAXY}/m2c_smooth_step/measurements.tar.gz", "{out}"],
        f"{GALAXY}/m2c_smooth_step/summary.json"),
    "wave-averages": (
        "m2/alfven/README.md", (), ["{old}/review_reference.py", "tests/reference/m2c_oblique_wave/a79e223d68"], None),
    "transient-mass": (
        "m2/events/MASS.md", (),
        ["{old}/review_mass.py", f"{EVENTS}_mass/790d0cab73", f"{EVENTS}_area", EVENTS, "{out}"],
        f"{EVENTS}_mass/790d0cab73/family.json"),
    "advective-screen-test": ("m2/alfven/moving_cubic/README.md", (), [f"{M2}/alfven/cleaning/test_screen.py"], None),
    "integer-bounds": (f"{WAVES}/b01-integer-bounds-20261215/README.md", (), [f"{M2}/alfven/cleaning/verify_integer_bounds.py"], None),
    "gauge-windows": (f"{WAVES}/b01-gauge-20261214/README.md", (), ["scripts/check_b01_gauge.py"], None),
    "gauge-windows-108": (f"{WAVES}/b01-gauge-w108-20261220/README.md", (), ["scripts/check_b01_extension.py", "--through", "108"], None),
    "transport-characteristics": ("m2/advection/ARCHIVE_REPLAY.md", (), [f"{M2}/advection/replay_characteristic.py"], None),
    "two-contacts-test": ("m2/events/TWO_CONTACTS.md", (), [f"{M2}/events/test_two_contacts.py"], None),
    "two-contact-levels-test": ("m2/events/TWO_CONTACTS.md", (), [f"{M2}/events/test_two_contact_levels.py"], None),
    "feasibility-test": ("m2/irregular-feasibility/README.md", PATHS, [f"{WITNESS}/test_feasibility.py"], None),
    "nonlinear-test": ("m2/irregular-nonlinear/README.md", PATHS, [f"{NONLINEAR}/test_nonlinear.py"], None),
    "axial-test": ("m2/irregular-components/README.md", PATHS, [f"{AXIAL}/test_audit.py"], None),
    "prediction-test": ("m2/irregular-screened/PREDICTION.md", PATHS, [f"{SCREENED}/test_prediction.py"], None),
    "parallel-evidence": ("docs/M3_PARALLEL_RESULTS.md", (), ["reana/m3/verify_evidence.py", "tests/reference/m3_parallel"], None),
    "opening-geometry": ("m4/moving-bins/owners/geometry/opening/README.md", (), [f"{MOVED}/geometry/opening/analyze_opening.py", f"{MOVERS}/22959bc2a3"], None),
    "matrix-assembly": ("m4/moving-bins/owners/projection/assembly/README.md", (), [f"{MOVED}/projection/assembly/analyze.py", f"{MOVERS}/741ad71e35"], None),
    "owner-metric": ("m4/moving-bins/owners/projection/metric/README.md", (), [f"{MOVED}/projection/metric/analyze.py", f"{MOVERS}/7f757efdc6"], None),
    "two-bin-scaling": ("m4/moving-bins/owners/scaling/README.md", (), [f"{MOVED}/scaling/replay_scaling.py"], None),
    "compact-rows": ("m4/moving-bins/owners/scaling/compact/README.md", (), [f"{MOVED}/scaling/compact/review_compact.py"], None),
    "fit-scaling": ("m4/moving-bins/owners/scaling/fits/README.md", (), [f"{MOVED}/scaling/fits/replay_fits.py"], None),
    "linear-scaling": ("m4/moving-bins/owners/scaling/linear/README.md", (), [f"{MOVED}/scaling/linear/replay_linear.py"], None),
    "peer-scaling": (
        "m4/moving-bins/owners/scaling/peers/README.md", (), [f"{MOVED}/scaling/peers/review_peers.py"],
        "tests/reference/m3_projection_peers/bc7ecaaf8d/slurm-summary.json"),
    "synchronized-scaling": (
        "m4/moving-bins/owners/scaling/synchronized/PLAN.md", (), [f"{MOVED}/scaling/synchronized/review_sync.py"],
        "tests/reference/m3_synchronized_rows/a3dd25d1e5/slurm-summary.json"),
    "gravity-blocks": ("m4/gravity-clocks/README.md", (), [f"{M4}/gravity-clocks/analyze.py"], None),
    "vortex-prefix": ("m4/drift-steps/scale/README.md", (), [f"{M4}/drift-steps/scale/review_prefix.py"], None),
    "vortex-test": ("m4/drift-steps/scale/RESULTS.md", (), [f"{M4}/drift-steps/scale/test_vortex.py"], None),
    "sampling-test": ("m4/adaptation/force_reference/SAMPLING.md", (), [f"{M4}/adaptation/force_reference/test_sampling.py"], None),
    "force-work-test": ("m4/adaptation/volume/work/force/README.md", (), [f"{VOLUME}/work/force/test_verify.py"], None),
    "refine-mesh-test": ("m4/adaptation/volume/work/flux/refine/REPRODUCE.md", (), [f"{REFINE}/test_mesh.py"], None),
    "refine-controls-test": ("m4/adaptation/volume/work/flux/refine/REPRODUCE.md", (), [f"{REFINE}/test_controls.py"], None),
    "refine-sampling-test": ("m4/adaptation/volume/work/flux/refine/REPRODUCE.md", (), [f"{REFINE}/test_sampling.py"], None),
    "refine-orders-test": ("m4/adaptation/volume/work/flux/refine/REPRODUCE.md", (), [f"{REFINE}/test_refinement.py"], None),
    "refine-particles-test": ("m4/adaptation/volume/work/flux/refine/REPRODUCE.md", (), [f"{REFINE}/particles/test_sample.py"], None),
    "gas-plane-test": ("m4/adaptation/volume/work/flux/refine/fluid/README.md", (), [f"{REFINE}/fluid/test_moving.py"], None),
    "gas-cadence-test": ("m4/adaptation/volume/work/flux/refine/fluid/cadence/README.md", (), [f"{REFINE}/fluid/cadence/test_cadence.py"], None),
    "gas-paths-test": ("m4/adaptation/volume/work/flux/refine/fluid/cadence/motion/README.md", (), [f"{REFINE}/fluid/cadence/motion/test_paths.py"], None),
    "matched-boxes": ("docs/C1_PERIODIC_DARK_MATTER.md", (), ["benchmarks/cosmology/replay_matched_boxes.py"], None),
    "core-flux-test": ("docs/CORE_FLUX_VALIDATION.md", (), ["scripts/test_core_flux_validation.py"], None),
    "wave-loop-test": ("tests/reference/m1_completion/ai_review/README.md", (), ["scripts/test_m1_wave_loop.py"], None),
    "completion-archive-test": ("tests/reference/m1_completion/ai_review/README.md", (), ["scripts/test_m1_archive.py"], None),
    "completion-snapshots": ("tests/reference/m1_completion/ai_review/README.md", (), ["tests/reference/m1_completion/ai_review/snapshot_check.py"], None),
    "final-acceptance": (
        "tests/reference/m1_final_acceptance/README.md", (),
        ["tests/reference/m1_final_acceptance/evidence/verify_final_review_evidence.py", "--outer", "tests/reference/m1_final_acceptance"], None),
    "reuse-parity": (f"{REUSE}_short/README.md", (), [f"{REUSE}_short/verify_parity.py"], None),
    "reuse-shock": (f"{REUSE}_shock_reference/README.md", (), [f"{REUSE}_shock_reference/reduce_reference.py", f"{REUSE}_shock_reference", "{tmp}/shock"], None),
    "incident-clocks": ("m3/incident-clocks/README.md", (), ["benchmarks/m3/incident-clocks/verify_incident.py"], None),
    "peer-faces": ("m3/peer-faces/README.md", (), ["benchmarks/m3/peer-faces/verify_faces.py"], None),
}

# Commits of the original files for {old}. A shallow clone has to fetch them.
OLD = {
    "smooth-step": ("scripts", {"review_m2c_smooth_step.py": "420f7dcdbbe511d84bec0234776ff047d60a687e"}),
    "wave-averages": (f"{M2}/alfven", {"fourier_cell.py": "a79e223d681b97d431cab9688beb9636a102027d"}),
    "transient-mass": (f"{M2}/events", {
        "s20_area.py": "15e91d3ebeb35c3ef0d85e63e8c8179c4817b02d",
        "s20_reference.py": "132620df41d7a87449ff875e2b5a9adee982ad87",
    }),
}

BITWISE = (
    "witness", "nonlinear", "screened", "prediction", "axial",
    "quartic-fields", "quintic-stokes", "edge-flux", "edge-accuracy", "joint-trace")

# Some replays start workers and rely on fork, which newer Pythons no longer
# choose. Everything else runs as with `python3 SCRIPT`.
START = """
import multiprocessing, os, runpy, sys
multiprocessing.set_start_method("fork")
sys.argv = sys.argv[1:]
sys.path[0] = os.path.dirname(os.path.abspath(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def same(a, b):
    """Equal up to rounding of floating-point numbers."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[key], b[key]) for key in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(same, a, b))
    return a == b or isinstance(a, float) and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-14)


def unpack(pattern, folder):
    """A tar archive into the folder, or a compressed file under its last two names."""
    found = sorted(ROOT.glob(pattern))
    if not found:
        raise FileNotFoundError(pattern)
    for path in found:
        if path.name.endswith(".tar.gz"):
            with tarfile.open(path) as archive:
                archive.extractall(folder, filter="data")
        else:
            target = folder / path.parent.name / path.stem
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(gzip.decompress(path.read_bytes()))


def restore(name, folder):
    """The scripts of a folder, some of them from an earlier commit."""
    source, files = OLD[name]
    folder.mkdir()
    for path in (ROOT / source).glob("*.py"):
        shutil.copy(path, folder)
    for file, commit in files.items():
        show = ["git", "show", f"{commit}:{source}/{file}"]
        (folder / file).write_bytes(subprocess.run(show, cwd=ROOT, check=True, capture_output=True).stdout)


def replay(name, paths, command, expected, archives=()):
    """What went wrong, or None."""
    bitwise = name in BITWISE
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(str(ROOT / p) for p in paths))
    env.update({f"{name}_NUM_THREADS": "1" for name in ("OMP", "MKL", "OPENBLAS", "RAYON")})
    if bitwise:
        # This OpenBLAS falls back to other loops on processors it does not know.
        env["OPENBLAS_CORETYPE"] = "SkylakeX"
    with tempfile.TemporaryDirectory() as folder:
        out, tmp, old = (Path(folder) / part for part in ("out.json", "archives", "old"))
        tmp.mkdir()
        if name in OLD:
            restore(name, old)
        for pattern in archives:
            unpack(pattern, tmp)
        words = [word.replace("{out}", str(out)).replace("{tmp}", str(tmp)).replace("{old}", str(old)) for word in command]
        done = subprocess.run([sys.executable, "-B", "-c", START, *words], cwd=ROOT, env=env, capture_output=True)
        if done.returncode:
            lines = done.stderr.decode(errors="replace").strip().splitlines() or ["no message"]
            return f"exit {done.returncode}: {lines[-1]}"
        result = out.read_bytes() if "{out}" in command else done.stdout
    if expected:
        want = (ROOT / expected).read_bytes()
        if result != want and (bitwise or not same(json.loads(result), json.loads(want))):
            return f"output differs from {expected}"
    return None


def avx512():
    """NumPy chooses its loops by processor, and the last bits differ."""
    info = Path("/proc/cpuinfo")
    return info.exists() and "avx512f" in info.read_text()


def main(names):
    if names == ["--list"]:
        for name, (page, _, command, *_) in CASES.items():
            print(f"{name:24} {page:46} {' '.join(command)}")
        return 0
    if names == ["--bitwise"]:
        names = BITWISE
    names = names or [name for name in CASES if name not in BITWISE]
    failed, skipped = [], [] if avx512() else [name for name in names if name in BITWISE]
    for name in skipped:
        print(f"SKIP {name}  ({CASES[name][0]}) processor without AVX-512")
    for name in [name for name in names if name not in skipped]:
        start = time.monotonic()
        page, *case = CASES[name]
        wrong = replay(name, *case)
        failed += [name] if wrong else []
        print(f"{'FAIL' if wrong else 'pass'} {time.monotonic() - start:6.1f} s  {name}  ({page})", wrong or "", flush=True)
    print(f"{len(names)} replays, {len(failed)} failed, {len(skipped)} skipped")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
