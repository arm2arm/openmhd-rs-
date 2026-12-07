"""Measure the registered C03 CT uncertainty extensions on common Cartesian cells."""

import argparse
import gzip
import json
import math
from pathlib import Path

from reference import EVOLUTION, pin, record, verified
from review_athena_refinement import restrict
from review_c03_fields import ct_endpoint, difference, statistics
from review_ct_workspace import CYCLE_ZERO, SCHEMA as WORKSPACE_REVIEW
from review_initial import BUDGET_LIMIT, require


COMPARISON_GRIDS = (8, 16)


def read(path):
    return json.loads(path.read_bytes())


def select(plan_path, archive, candidate):
    plan = read(plan_path)
    local = plan_path.parent
    case = json.loads(verified(candidate / "input/case.json", plan["candidate_case"]))
    verified(candidate / "inputs.sha256", plan["candidate_manifest"])
    registry = json.loads(verified(local / "registered-extension.json", case["extension"]))
    selected = registry["cases"][case["profile"]]
    require(registry["full_C03"] is False
            and (case["n"], case["fixture"], case["flux"], case["target_time"], case["cfl_number"],
                 case["xorder"], case["comparison_workflow"])
            == tuple(selected[k] for k in ("n", "fixture", "flux", "end_time", "cfl_number", "xorder",
                                           "comparison_workflow")) and case["calibration"] is False,
            "the registered independent CT extension")
    references = json.loads(verified(archive / "references.json", plan["reference_inventory"]))
    anchor = references[plan["anchor"]]
    old = anchor["case"]
    require(anchor["workflow"] == case["comparison_workflow"] and anchor["file"] == plan["anchor"] + ".tab.gz"
            and selected["reference_evidence"] == f"tests/reference/m2c_c03_initial/{anchor['reference']}/verification.json"
            and old["n"] == 64 and case["n"] in (old["n"], 2 * old["n"])
            and all(case[k] == old[k] for k in ("fixture", "flux", "target_time", "build", "build_workflow"))
            and old["calibration"] is False and 0 <= anchor["budget"] <= BUDGET_LIMIT,
            "the original verified finest CT reference")
    original_input = verified(local / "anchor.athinput", old["input"])
    current_input = verified(candidate / "input/athinput.initial", case["input"])
    current_cfl = f"cfl_number = {selected['cfl_number']}\n".encode()
    original_cfl = f"cfl_number = {selected['comparison_cfl_number']}\n".encode()
    order = f"xorder = {case['xorder']}\n".encode()
    require(original_input.count(original_cfl) == original_input.count(order) == 1
            and original_input.replace(original_cfl, current_cfl) == current_input,
            "the only allowed configuration difference is the registered CFL change")
    return plan, case, anchor


def settled_endpoint(candidate, case, job):
    output = candidate / "output"
    closure = read(output / "verified.json")
    workflow = f"slurm/{job}"
    require(job.isascii() and job.isdecimal() and not job.startswith("0")
            and closure["workflow"] == workflow and closure["selection"] == case
            and closure["passed"] is True and closure["physical_C03"] is False
            and (output / "returncode.txt").read_text().strip() == "0",
            "the exact successful Slurm reference allocation")
    review = json.loads(verified(output / "evolution/review.json", closure["review"]))
    native = json.loads(verified(output / "evolution/result.json", review["native_receipt"]))
    cycle_zero = json.loads(verified(output / "cycle-zero/review.json", closure["cycle_zero"]))
    initial, endpoint = (native["snapshots"][name] for name in ("initial", "endpoint"))
    require(native["schema"] == EVOLUTION and native["case"] == case and native["applied_input"] == case["input"]
            and native["command"]["returncode"] == 0 and native["command"]["timed_out"] is False
            and review["schema"] == WORKSPACE_REVIEW and review["passed"] is True
            and review["physical_C03"] is False
            and review["origin"]["workflow"] == workflow + "/cycle-zero" and review["origin"]["selection"] == case
            and review["origin"]["cycle_zero_review"] == closure["cycle_zero"]
            and cycle_zero["schema"] == CYCLE_ZERO and cycle_zero["selection"] == case
            and cycle_zero["passed"] is True and cycle_zero["physical_C03"] is False
            and cycle_zero["table"] == review["origin"]["table"] == initial["table"] and initial["cycle"] == 0
            and initial["time"] == 0.
            and set(review["checks"]) == {"material_budget", "pressure_response", "strictly_above_default_pressure_floor"}
            and all(value is True for value in review["checks"].values())
            and all(0 <= value <= BUDGET_LIMIT for value in review["normalized_material_drift"])
            and review["time"] == endpoint["time"] == float(case["target_time"])
            and review["cycle"] == endpoint["cycle"] > 0, "joined native, cycle-zero and independent endpoint reports")
    return dict(case=case, endpoint=endpoint, diagnostics=review["diagnostics"]["endpoint"],
                workflow=workflow, initial_table=initial["table"], reviewer=closure["review"],
                cycle_zero=closure["cycle_zero"], budget=max(review["normalized_material_drift"]))


def restricted_endpoint(path, selected):
    event, case = selected["endpoint"], selected["case"]
    raw = gzip.decompress(verified(path, event["compressed_table"]))
    require(pin(raw) == event["table"] and event["time"] == float(case["target_time"]) and event["cycle"] > 0,
            "the same complete target-time CT endpoint bytes")
    grid, facts = ct_endpoint(raw, case["n"], event["time"], event["cycle"])
    require(facts == selected["diagnostics"], "the replayed native CT minima and staggered divergence")
    return {n: restrict(grid, n) for n in COMPARISON_GRIDS}


def compare(anchor_path, anchor, later_path, later):
    require(all(anchor["case"][key] == later["case"][key] for key in ("fixture", "target_time")),
            "both Cartesian arrays represent the same fixture and time")
    left, right = restricted_endpoint(anchor_path, anchor), restricted_endpoint(later_path, later)
    result = {}
    for n in COMPARISON_GRIDS:
        fields = [statistics(state[n], anchor["case"]["fixture"]) for state in (left, right)]
        a, b = [item["resolved_spectrum"]["magnetic_energy_by_shell"] for item in fields]
        result[str(n)] = dict(observed_l1=difference(left[n], right[n]),
                              resolved_magnetic_spectral_l1=math.fsum(abs(x-y) for x, y in zip(a, b)),
                              reference=fields[0], extension=fields[1])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("reference_archive", type=Path)
    parser.add_argument("candidate_stage", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--preflight", action="store_true")
    args = parser.parse_args()
    plan, case, anchor = select(args.plan, args.reference_archive, args.candidate_stage)
    if args.preflight:
        record(args.output, dict(profile=case["profile"], reference=anchor["workflow"],
                                 expected_slurm_job=plan["candidate_job"], candidate_result_read=False))
        return
    later = settled_endpoint(args.candidate_stage, case, plan["candidate_job"])
    if case["n"] == anchor["case"]["n"]:
        require(later["initial_table"] == anchor["initial_table"],
                "the timestep comparison starts from the same exact CT state")
    result = compare(args.reference_archive / anchor["file"], anchor,
                     args.candidate_stage / "output/evolution/endpoint.tab.gz", later)
    record(args.output, dict(schema="openmhd-c03-ct-extension-uncertainty-v1",
                            profile=case["profile"], reference=anchor, extension=later, common_grids=result,
                            physical_C03=False))


if __name__ == "__main__":
    main()
