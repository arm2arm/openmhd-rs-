"""Write the F01 scoped-qualification and F02 release-prerequisite records (issue #9).

Usage, from the repository root:

    python3 benchmarks/m2/advection/record_f01_qualification.py [--check]

Every number is read from the archived decision files under
tests/reference/m2c_one_box_transport/low-dissipation-point-v1, and every cited
file is hashed. Archive hashes recorded inside the decision files are recomputed
from the archive bytes. The script stops on any mismatch. With --check it
regenerates both records in memory and fails if the committed files differ.
"""
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CHECK = sys.argv[1:] == ["--check"]
if sys.argv[1:] not in ([], ["--check"]):
    raise SystemExit(__doc__)
GENERATOR = "benchmarks/m2/advection/record_f01_qualification.py"
LD = "tests/reference/m2c_one_box_transport/low-dissipation-point-v1"
F02_DIR = "tests/reference/m2c_compact_fields/7e877d8069"
NATIVE = "1ac1e48f9db0948c9c48716eb4a730c813001585"
BINARY = "6010de0ab3c6448d7f19b1203465a2df2803f673d8bb393ea1fdee810fd6a279"
REVIEW_REVISION = "33fcc76b310b0bd3148984c52f618a7e34b60910"
QUALIFICATION_ID = "openmhd-f01-periodic-kinematic-low-dissipation-v1"
ROUNDOFF_ID = "openmhd-f01-cartesian-roundoff-v1"


def fail(message):
    raise SystemExit("record check failed: " + message)


# Design texts at the 1 December decision and the exact native transport
# implementation under review. Documentation and solver development continue.
HISTORICAL = {
    "docs/galaxy/MOVING_MHD_STAGE_SPEC.md": (
        "f60ba90b878e2c895cfed53ae8f90d4385257c35",
        "081a64b41617cbb683e14fb39d7607e7ca0f57dce8e75d849f30b1a2d64ac2b4",
    ),
    "docs/galaxy/MESH_3D_SPEC.md": (
        "f60ba90b878e2c895cfed53ae8f90d4385257c35",
        "32e5ed2af3097c8106896fcb262a751ee37fe06dbf927f510e03952b5826b4ac",
    ),
    "crates/mhd-vector-pot/src/moving3/kinematic.rs": (
        NATIVE,
        "66b861fd958baf31047483fd8b9ca5561b339668272cd398da0de91c228ea587",
    ),
}


def blob(path):
    if path in HISTORICAL:
        revision, digest = HISTORICAL[path]
        fixture = ROOT / LD / "qualification-inputs" / (Path(path).name + ".gz")
        data = gzip.decompress(fixture.read_bytes())
        if hashlib.sha256(data).hexdigest() != digest:
            fail(f"historical input mismatch for {revision}:{path}")
        return data
    # Evidence must be present in the checkout, including in a source tarball.
    return (ROOT / path).read_bytes()


def ident(path):
    data = blob(path)
    return {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def load(path):
    return json.loads(blob(path))


def verify_archive(record_path, record):
    arch = record.get("archive") or {}
    name, digest = arch.get("name"), arch.get("sha256")
    if not name or not digest:
        fail("no archive identity in " + record_path)
    path = str(Path(record_path).parent / name)
    got = ident(path)
    if got["sha256"] != digest:
        fail("archive hash mismatch for " + path)
    return got


def decision_of(record):
    if "decision" in record and isinstance(record["decision"], dict) and "levels" in record["decision"]:
        return record["decision"]
    for value in record.values():
        if isinstance(value, dict):
            found = decision_of(value)
            if found:
                return found
    return None


# ---- 20 strict ladders -------------------------------------------------------
ladder_paths = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / LD / "ladders").glob("*.json"))
ladder_paths.append(LD + "/fixed-ladder.json")
strict = []
for path in ladder_paths:
    record = load(path)
    dec = decision_of(record)
    if dec is None:
        fail("no decision in " + path)
    family = "-".join([dec["family"][1], dec["family"][0], dec["family"][2]])
    if dec.get("source") != NATIVE or dec.get("binary_sha256") != BINARY:
        fail("source or binary differs in " + path)
    levels = dec["levels"]
    if [lv["n"] for lv in levels] != [8, 16, 32] or not all(lv["complete"] and lv["passed"] for lv in levels):
        fail("incomplete or failed level in " + path)
    entry = {
        "family": family,
        "decision": ident(path),
        "archive": verify_archive(path, record),
        "passed": dec["passed"],
        "field_passed": dec["field_passed"],
        "mean_passed": dec["mean_passed"],
        "strict_divergence_decrease": dec["strict_divergence_decrease"],
        "finest_three_order": dec["finest_three_order"],
        "relative_l1": [lv["relative_l1"] for lv in levels],
        "accepted_steps": [lv["steps"] for lv in levels],
        "max_stage_mean": max(lv["max_stage_mean"] for lv in levels),
        "max_endpoint_mean": max(lv["max_endpoint_mean"] for lv in levels),
        "native_workflow_uuids": [lv["uuid"] for lv in levels],
    }
    files = ((record.get("report") or {}).get("job") or {}).get("files") or {}
    if "n32/result.json" in files:
        entry["n32_result_sha256"] = files["n32/result.json"]
    if dec["family"][0] == "comoving":
        entry["max_discrete_b_drift"] = max(lv["max_b_drift"] for lv in levels)
        entry["max_reduced_a_drift"] = max(lv["max_reduced_a_drift"] for lv in levels)
        if entry["max_discrete_b_drift"] > 1e-10 or entry["max_reduced_a_drift"] > 1e-10:
            fail("rigid drift above 1e-10 in " + path)
    if not (dec["passed"] and all(dec["strict_divergence_decrease"].values())):
        fail("strict ladder not passing: " + path)
    strict.append(entry)
strict.sort(key=lambda e: e["family"])
if len(strict) != 20 or len({e["family"] for e in strict}) != 20:
    fail("expected 20 distinct strict ladders")

by_motion = {}
for e in strict:
    by_motion.setdefault(e["family"].split("-")[-2], []).append(e)
gated = [e for e in strict if "-comoving-" not in e["family"]]
deforming = by_motion["deforming"]
strict_summary = {
    "ladders": len(strict),
    "by_motion": {m: len(v) for m, v in sorted(by_motion.items())},
    "all_passed": True,
    "fixed_and_deforming_order_range": [min(e["finest_three_order"] for e in gated),
                                        max(e["finest_three_order"] for e in gated)],
    "deforming_order_range": [min(e["finest_three_order"] for e in deforming),
                              max(e["finest_three_order"] for e in deforming)],
    "finest_relative_l1_range": [min(e["relative_l1"][2] for e in strict),
                                 max(e["relative_l1"][2] for e in strict)],
    "deforming_finest_relative_l1_range": [min(e["relative_l1"][2] for e in deforming),
                                           max(e["relative_l1"][2] for e in deforming)],
    "max_normalized_stage_mean_error": max(e["max_stage_mean"] for e in strict),
    "max_normalized_endpoint_mean_error": max(e["max_endpoint_mean"] for e in strict),
    "max_rigid_discrete_drift": max(max(e["max_discrete_b_drift"], e["max_reduced_a_drift"])
                                    for e in by_motion["comoving"]),
}

# ---- four Cartesian roundoff diagnostics ------------------------------------
cart_path = LD + "/cartesian32-diagnostics.json"
cart = load(cart_path)
if not cart.get("passed") or cart.get("native") != NATIVE:
    fail("Cartesian suite not passing or wrong native source")
cartesian = []
fractions, offmode, indep, detect = [], [], [], []
for family, item in sorted(cart["results"].items()):
    result = item["report"]["result"]
    audit, original = result["audit"], result["original"]
    if result.get("schema") != ROUNDOFF_ID or not result.get("passed"):
        fail("diagnostic not passing for " + family)
    if original["passed"] or original["strict_divergence_decrease"] != {
            "cell_ls": False, "face_limited": True, "face_mean": False}:
        fail("unexpected original strict verdict for " + family)
    lv = audit["levels"]
    for level in lv:
        fractions += list(level["rms_fraction_of_budget"].values())
        offmode.append(level["relative_off_mode_potential_l2"])
        indep += level["independent_max_difference"]
        detect += [x / level["static_comparison_budget"] for x in level["perturbed_rms"]]
    cartesian.append({
        "family": family,
        "diagnostic_passed": True,
        "checks": result["checks"],
        "original_strict_verdict": {
            "passed": original["passed"],
            "field_passed": original["field_passed"],
            "mean_passed": original["mean_passed"],
            "strict_divergence_decrease": original["strict_divergence_decrease"],
        },
        "finest_three_order": original["finest_three_order"],
        "relative_l1": [x["relative_l1"] for x in original["levels"]],
        "max_rms_fraction_of_static_budget": max(max(x["rms_fraction_of_budget"].values()) for x in lv),
        "limited_face_rms": [x["native_rms"]["face_limited"] for x in lv],
        "unequal_wave_rms": [x["mixed_wave_rms"] for x in lv],
        "workflow_uuids": [x["uuid"] for x in lv],
    })
if len(cartesian) != 4:
    fail("expected four Cartesian families")
cartesian_summary = {
    "identifier": ROUNDOFF_ID,
    "families": [c["family"] for c in cartesian],
    "all_passed": True,
    "record": ident(cart_path),
    "archive": verify_archive(cart_path, cart),
    "max_centered_rms_fraction_of_static_budget": max(fractions),
    "max_relative_off_mode_potential_l2": max(offmode),
    "max_independent_cellwise_difference": max(indep),
    "min_injected_compressive_mode_over_budget": min(detect),
    "finest_relative_l1": {"fixed": max(c["relative_l1"][2] for c in cartesian if "-fixed-" in c["family"]),
                           "comoving": max(c["relative_l1"][2] for c in cartesian if "-comoving-" in c["family"])},
    "fixed_finest_three_order": min(c["finest_three_order"] for c in cartesian if "-fixed-" in c["family"]),
    "static_budget": "128 * binary64 epsilon * ((2*pi + |B0|_2)/h + 1/h^2)",
}

# ---- five four-hour continuations -------------------------------------------
continuations = []
for path in sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / LD / "walltime-recovery").glob("*-extension.json")):
    record = load(path)
    if record["spec"]["timeout"] != 14400 or not record["passed_endpoint"] or not record["command_timing_consistent_with_timeout"]:
        fail("continuation record not as expected: " + path)
    family = Path(path).name.removesuffix("-extension.json")
    continuations.append({
        "family": family,
        "record": ident(path),
        "archive": verify_archive(path, record),
        "original_record": ident(str(Path(path).parent / (family + "-original.json"))),
        "original_workflow_uuid": record["original"],
        "original_accepted_steps_at_two_hours": record["accepted_steps"],
        "replacement_workflow_uuid": record["replacement"]["uuid"],
        "replacement_workflow": record["replacement"]["workflow"],
        "timeout_seconds": {"original": 7200, "replacement": record["spec"]["timeout"]},
        "replacement_endpoint_passed": record["passed_endpoint"],
        "replacement_result_sha256": record["replacement"]["outputs"]["result.json"]["sha256"],
    })
if len(continuations) != 5:
    fail("expected five continuations")
ladder_by_family = {e["family"]: e for e in strict}
for c in continuations:
    ladder = ladder_by_family.get(c["family"])
    if ladder is None or ladder.get("n32_result_sha256") != c["replacement_result_sha256"]:
        fail("continuation endpoint is not the 32-cubed endpoint of its ladder: " + c["family"])
    c["ladder_uses_replacement_endpoint"] = True

supporting = [ident(LD + "/" + name) for name in (
    "verified-controls.json", "frozen-rates.json", "paired-crossings.json", "prepared-matrix.json",
    "prepared-matrix-audit.json", "coarse-matrix.json", "first-refinements.json",
    "cubic-first-refinements.json", "deforming-step-timings.json", "paired-deforming-step-timings.json",
    "walltime-recovery/continuation-111128Z.json")]

qualification = {
    "schema": "openmhd.m2c.f01-scoped-qualification.v1",
    "milestone": "M2c",
    "issue": 9,
    "benchmark": "F01",
    "qualification": QUALIFICATION_ID,
    "decision": "qualified within the stated scope",
    "registered_f01_strict_gate": "open",
    "date_utc": "2026-12-01",
    "authorization": (
        "On 2026-11-30 23:21 UTC the project owner asked to record the scoped qualification recommended by the "
        "independent review before the F02 release; on 2026-12-01 the owner asked to continue and chose the "
        "scoped delimitation of the F02 geometric-conservation prerequisite (prompt.md). The registered F01 "
        "strict gate is not reported as passed: the four fixed and rigid Cartesian families keep their failed "
        "strict divergence verdicts and their 32-cubed strict jobs stay held."),
    "scope": {
        "transport": "low-dissipation-point-v1",
        "geometry": "single-tessellation-v1",
        "native_source": NATIVE,
        "binary_sha256": BINARY,
        "problem": ("Prescribed kinematic transport of the registered O02 periodic vector potential in the unit "
                    "periodic cube under the constant physical flow (1, 1/2, -1/4) to t = 1, advective gauge "
                    "phi = 0. No gas degrees of freedom and no fluid backreaction."),
        "resolutions": [8, 16, 32],
        "meshes": {"regular": "Cartesian", "original": "jitter seed 20261122",
                   "fresh-a": "jitter seed 2026112701", "fresh-b": "jitter seed 2026112702"},
        "motions": {"fixed": "laboratory-fixed generators", "comoving": "rigid translation with the flow",
                    "deforming": "registered M02 shear 0.05*(sin 2 pi y0, sin 2 pi z0, sin 2 pi x0)"},
        "mean_fields": {"zero": [0, 0, 0], "imposed": [0.3, -0.2, 0.4]},
        "families": 24,
        "completed_endpoints": 72,
    },
    "basis": {
        "strict_ladders": strict_summary,
        "cartesian_roundoff_diagnostic": cartesian_summary,
        "walltime_continuations": {
            "count": len(continuations),
            "rule": ("One separately named four-hour workflow per 32-cubed deforming crossing that REANA recorded "
                     "as failed at the original two-hour command limit before t = 1. Same executable, inputs and "
                     "resources; only the timeout changed from 7200 s to 14400 s."),
            "all_endpoints_passed": True,
        },
        "exact_zero_operators": (
            "On the fixed or rigidly translated Cartesian mesh, the cell least-squares divergence (six equal-area "
            "face neighbours) and the arithmetic-mean face divergence both reduce to the centred difference "
            "(b(x+h e_j) - b(x-h e_j)) / (2h). Its symbol is parallel to the shared-face curl symbol on every "
            "registered equal-wave Fourier mode, and it annihilates the constant harmonic field, so both "
            "estimators vanish in exact arithmetic and measure roundoff. The nonlinear limited-face divergence is "
            "a separate operator and decreased strictly at both refinements in all four families."),
    },
    "retained_original_verdicts": [
        {"what": "Four fixed and rigid Cartesian families under the registered strict F01 rule",
         "verdict": "failed: cell least-squares and mean-face divergence did not decrease strictly; limited face decreased",
         "record": ident(LD + "/first-refinements.json")},
        {"what": "Original one-box transport profile (source c3ff2b0, protocol bc35d81047)",
         "verdict": "16 reviewed three-resolution comparisons: 5 passed all checks, 11 missed the divergence requirement",
         "record": ident("docs/galaxy/RESEARCH_HANDOFF_20261129.md")},
        {"what": "Opt-in compact-donor, quadratic-face, compact-upwind-point and blended-upwind-point pilots",
         "verdict": "each missed the strict three-estimator divergence decrease on at least one measured 8-to-16-cubed pair",
         "records": [ident("benchmarks/m2/advection/" + name) for name in (
             "COMPACT_DONOR.md", "QUADRATIC_FACE_TRANSPORT.md", "COMPACT_UPWIND_POINT.md",
             "BLENDED_UPWIND_POINT.md")]},
        {"what": "Original static O02 strict criterion",
         "verdict": "failed and retained with its results in the M2b scoped acceptance",
         "record": ident("tests/reference/m2b_static_operators/acceptance.json")},
    ],
    "not_covered": [
        "Historical defaults and every other transport or geometry profile.",
        "Any exception from strict divergence decrease outside the four fixed or rigid Cartesian equal-wave "
        "families, including the limited face, initially Cartesian deforming meshes, irregular meshes and other "
        "Fourier support.",
        "Gas dynamics, fluid backreaction, coupled moving MHD and the coupled increment/GCL stage design.",
        "State-dependent mesh motion, topology-event certification beyond the M02 scope, bounded domains, boosts, "
        "restarts and distributed execution.",
        "F02, C01, C02, C03, M2c acceptance and issue #9 acceptance.",
    ],
    "independent_review": {
        "kind": "Read-only AI review of archived workflow identities, decisions and bytes; no new physics, build or workflow",
        "date_utc": "2026-11-30",
        "repository_revision": REVIEW_REVISION,
        "recommendation": (
            "Keep the original F01 strict gate open and the four Cartesian 32-cubed strict jobs held, while "
            "accepting the evidence for a separately named periodic kinematic qualification of opt-in "
            "low-dissipation-point-v1 at native 1ac1e48 if the coordinator explicitly approves that scope. Keep the "
            "roundoff diagnostic scoped to those four families and both centred means."),
        "reported": {
            "unique_completed_endpoints": 72, "families": 24, "strict_ladders_passed": 20,
            "cartesian_diagnostics_passed": 4, "continuations_byte_matched": 5,
            "verified_controls": {"rust": 47, "python": 10},
        },
    },
    "recheck_2026-12-01": (
        "Before recording, the 20 strict decisions, the Cartesian suite and the five continuation records were "
        "re-read; every archive hash in them was recomputed from the archive bytes, and every number in this "
        "record was generated from those files."),
    "generator": GENERATOR,
    "evidence": {
        "strict_ladders": strict,
        "cartesian_families": cartesian,
        "continuations": continuations,
        "supporting": supporting,
    },
}

def emit(path, record):
    text = json.dumps(record, indent=1, ensure_ascii=False) + "\n"
    target = ROOT / path
    if CHECK:
        if not target.exists() or target.read_text() != text:
            fail(path + " differs from the regenerated record")
    else:
        target.write_text(text)
    data = text.encode()
    return {"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


q_ident = emit(LD + "/f01-qualification.json", qualification)

# ---- F02 release prerequisites -----------------------------------------------
plan = load(F02_DIR + "/candidate-plan.json")
prep = load(F02_DIR + "/profile-preparation.json")
lineage = plan["lineage"]
if lineage["source"] != NATIVE or lineage["binary_sha256"] != BINARY or lineage["transport"] != "low-dissipation-point-v1" \
        or lineage["geometry"] != "single-tessellation-v1" or len(plan["cases"]) != 144:
    fail("F02 candidate plan does not match the qualified profile")
if not prep["passed"] or prep["physical_crossings_executed"] != 0:
    fail("F02 preparation record unexpected")
kin = blob("crates/mhd-vector-pot/src/moving3/kinematic.rs").decode("utf-8")
low = kin.lower()
if any(word in low for word in ("sweep", "gcl", "swept", "ledger", "conserv")) \
        or low.count("volume") != low.count("volume centroid"):
    fail("kinematic source mentions volume integrals or sweeps; re-examine the delimitation")
m02 = load("tests/reference/m2_prescribed_motion/20261129-m02.json")
orders = m02["smooth"]["orders"]
heun = [o for k, v in orders.items() if "heun" in k for o in v["orders"]]
euler = [o for k, v in orders.items() if "euler" in k for o in v["orders"]]

prerequisites = {
    "schema": "openmhd.m2c.f02-release-prerequisites.v1",
    "milestone": "M2c",
    "issue": 9,
    "benchmark": "F02",
    "date_utc": "2026-12-01",
    "candidate_plan": {**ident(F02_DIR + "/candidate-plan.json"), "cases": len(plan["cases"]),
                       "transport": lineage["transport"], "geometry": lineage["geometry"],
                       "native_source": lineage["source"], "binary_sha256": lineage["binary_sha256"]},
    "registered_prerequisites": plan["prerequisites"],
    "F01": {
        "status": "satisfied within scope by " + QUALIFICATION_ID,
        "record": q_ident,
    },
    "accepted incremental/GCL design": {
        "status": "delimited to the prescribed kinematic one-box path (owner decision, 2026-12-01)",
        "decision": ("The owner chose to record a scoped delimitation instead of measuring GCL defects on the "
                     "F02 stage sequences or waiting for the coupled stage-design review."),
        "design": ("F02 runs the F01-qualified kinematic stage sequence: two-stage Heun transport of centroid "
                   "point potentials with low-dissipation-point-v1, rates at the old geometry and at the predicted "
                   "endpoint on a fresh periodic tessellation (single-tessellation-v1). The endpoint geometry is "
                   "authoritative. The update carries no conservative volume integral, so no swept-volume (GCL) "
                   "correction enters it; the measured source module has no gas variables and no volume or sweep "
                   "terms."),
        "source_checked": {"path": "crates/mhd-vector-pot/src/moving3/kinematic.rs", "revision": NATIVE},
        "evidence": [
            {"what": "M02 prescribed periodic shear and 54 transient-face paths",
             "record": ident("tests/reference/m2_prescribed_motion/20261129-m02.json"),
             "review": ident("tests/reference/m2_prescribed_motion/8477d9f19c-fb79daba86/m02/review.json"),
             "measured": {"heun_gcl_order_range": [min(heun), max(heun)],
                          "euler_gcl_order_range": [min(euler), max(euler)],
                          "scope": m02["scope"]}},
            {"what": "Swept volumes against rebuilt cell volumes, including a face birth",
             "record": ident("docs/galaxy/M2_BACKEND_COMPARISON.md")},
            {"what": "S-CENTROID prescribed face speeds, volume rates and actual centroid velocities (50 REANA cases)",
             "record": ident("docs/galaxy/M2C_CENTROID_RATES.md")},
            {"what": "S-CDOT moving periodic point curl (10 REANA selections)",
             "record": ident("docs/galaxy/M2C_MOVING_CURL_RESULTS.md")},
            {"what": "O02-O03 static operators within the M2b scoped acceptance",
             "record": ident("tests/reference/m2b_static_operators/acceptance.json")},
            {"what": "Eight deforming F01 ladders on the same shear, 8-cubed to 32-cubed, to t = 1",
             "record": q_ident,
             "measured": {"order_range": strict_summary["deforming_order_range"],
                          "finest_relative_l1_range": strict_summary["deforming_finest_relative_l1_range"],
                          "max_normalized_stage_mean_error": max(e["max_stage_mean"] for e in deforming)}},
        ],
        "limits": [
            "M02 measured the GCL defect and correction only for 64 and 512 cells to t = 0.1. No GCL defect was "
            "measured on the 8-cubed to 32-cubed F02 stage sequences, because the kinematic update does not use one.",
            "The delimitation covers prescribed kinematic transport without gas only.",
        ],
        "moved_to_C01": ("The coupled moving-covariant-heun-increment-v2 stage scheme with gcl-shared-sweep-v1 "
                         "(MOVING_MHD_STAGE_SPEC.md; MESH_3D_SPEC.md section 6.2) remains unreviewed and unaccepted. "
                         "It is a C01 prerequisite together with C01's registered full stage/coupling review."),
        "design_documents": [ident("docs/galaxy/MOVING_MHD_STAGE_SPEC.md"), ident("docs/galaxy/MESH_3D_SPEC.md")],
    },
    "readiness_evidence": {
        "preparation": {**ident(F02_DIR + "/profile-preparation.json"), "controls_passed": 9,
                        "physical_crossings_executed": prep["physical_crossings_executed"]},
        "profile_compatibility": {**ident("tests/reference/m2c_compact_fields/6fc232f21a/profile-controls.json"),
                                  "controls_passed": 28},
        "transport_controls": {**ident("tests/reference/m2c_compact_fields/3b5f79f30a/index.json"),
                               "controls_passed": 18},
    },
    "release": ("Neither registered prerequisite blocks physical release any longer. The 144 staged crossings run "
                "as separately named REANA workflows with their registered resources; per-case reviews and the 48 "
                "three-resolution reductions decide F02 under its registered gates. Nothing in this record starts "
                "a workflow or reports an F02 result."),
    "not_covered": ["F02 acceptance", "C01 and coupled moving MHD", "M2c acceptance", "issue #9 acceptance"],
    "generator": GENERATOR,
}
p_ident = emit(F02_DIR + "/release-prerequisites.json", prerequisites)

print(json.dumps({
    "f01_qualification": q_ident,
    "mode": "check" if CHECK else "written",
    "f02_prerequisites": p_ident,
    "strict": strict_summary,
    "cartesian": {k: v for k, v in cartesian_summary.items() if k not in ("record", "archive", "families")},
    "continuations": [(c["family"], c["original_workflow_uuid"][:8], c["replacement_workflow_uuid"][:8],
                       c["original_accepted_steps_at_two_hours"]) for c in continuations],
    "m02_orders": {"heun": [min(heun), max(heun)], "euler": [min(euler), max(euler)]},
}, indent=1))
