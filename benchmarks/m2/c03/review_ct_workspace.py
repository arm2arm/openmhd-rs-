"""Review the two native CT tables directly in their REANA workflow workspace."""

import argparse
import gzip
import json
from pathlib import Path
from uuid import UUID

from reference import EVOLUTION, FIXTURES, RUN, pin, record, verified
from review_athena_refinement import initial_grid, restrict
from review_c03_fields import ct_endpoint, difference
from review_ct_target_refinement import endpoint_pair
from review_evolution import initial_scales
from review_initial import BUDGET_LIMIT, require


SCHEMA = "openmhd-c03-ct-workspace-review-v1"
CYCLE_ZERO = "openmhd-c03-ct-workspace-cycle-zero-v1"
PART_SIZE = 600_000


def export_parts(workspace, label, compressed):
    parts = {}
    for offset in range(0, len(compressed), PART_SIZE):
        name = f"ct-{label}.part{offset // PART_SIZE:04d}"
        block = compressed[offset : offset + PART_SIZE]
        with (workspace / name).open("xb") as stream:
            stream.write(block)
        parts[name] = pin(block)
    return dict(compressed_table=pin(compressed), parts=parts)


def review_cycle_zero(workspace, inputs):
    case = json.loads((inputs / "case.json").read_bytes())
    native_bytes = (workspace / "result.json").read_bytes()
    native = json.loads(native_bytes)
    n, fixture = case["n"], case["fixture"]
    require(type(n) is int and n in (32, 64, 128) and fixture in FIXTURES and case["target_time"] == FIXTURES[fixture]
            and native["schema"] == RUN and native["case"] == case
            and pin((inputs / "athinput.initial").read_bytes()) == case["input"],
            "the exact selected cycle-zero reference")
    argv = ["./athena", "-i", "athinput.initial", f"problem/fixture={fixture}",
            f"time/tlim={FIXTURES[fixture]}", "time/nlim=0",
            *(f"mesh/nx{axis}={n}" for axis in (1, 2, 3))]
    log = verified(workspace / "run.log", native["log"])
    execution = native["command"]
    require(execution["argv"] == argv and execution["returncode"] == 0
            and execution["timed_out"] is False and b"Terminating on cycle limit" in log.splitlines(),
            "observed zero-cycle native termination")
    compressed = verified(workspace / "initial.tab.gz", native["compressed_table"])
    raw = gzip.decompress(compressed)
    require(pin(raw) == native["table"], "exact full original CT cycle-zero table")
    _, facts = initial_grid(raw, fixture, n)
    return dict(schema=CYCLE_ZERO, selection=case, native_receipt=pin(native_bytes),
                table=native["table"], compressed_table=native["compressed_table"],
                diagnostics=facts, passed=True, physical_C03=False)


def compare_coarser(inputs, case, native_data):
    origin = json.loads(verified(inputs / "coarse-origin.json", case["coarse_origin"]))
    require(case["n"] == 64 and origin["fixture"] == case["fixture"]
            and origin["time"] == float(case["target_time"])
            and origin["flux"] == case["flux"] and origin["input"] == case["input"]
            and origin["build"] == case["build"] and origin["build_workflow"] == case["build_workflow"]
            and set(origin["levels"]) == {"32"}, "same physical profile at both CT resolutions")
    coarse, diagnostics = endpoint_pair(inputs, 32, origin)
    return dict(origin=origin, coarse_diagnostics=diagnostics,
                adjacent={label: difference(coarse[label], restrict(native_data[label], 32))
                          for label in ("initial", "endpoint")},
                endpoint_on_n8=difference(restrict(coarse["endpoint"], 8),
                                          restrict(native_data["endpoint"], 8)))


def review(workspace, inputs, *, slurm_job_id=None):
    case = json.loads((inputs / "case.json").read_bytes())
    original = json.loads((inputs / "cycle-zero-origin.json").read_bytes())
    plan = json.loads((inputs / "review-plan.json").read_bytes())
    native_bytes = (workspace / "result.json").read_bytes()
    native = json.loads(native_bytes)
    require(native["schema"] == EVOLUTION and native["case"] == case and case["calibration"] is False
            and native["applied_input"] == case["input"] and pin((inputs / "athinput.initial").read_bytes()) == case["input"]
            and case["n"] in plan["levels"] and case["fixture"] == plan["fixture"] and case["target_time"] == plan["end_time"]
            and case["flux"] == plan["flux"] and plan["full_C03"] is False,
            "original scoped reference invocation and immutable physical input")
    workflow = original["workflow"]
    if slurm_job_id is None:
        valid_origin = str(UUID(workflow)) == workflow
    else:
        require(slurm_job_id.isdecimal() and "cycle_zero_review" in original,
                "Slurm allocation and separate cycle-zero review")
        valid_origin = workflow == f"slurm/{slurm_job_id}/cycle-zero"
    require(original["selection"] == case and valid_origin,
            "the independently retained original cycle-zero selection")
    execution = native["command"]
    log = verified(workspace / "run.log", native["log"])
    require(execution["returncode"] == 0 and execution["timed_out"] is False
            and "time/nlim=-1" in execution["argv"] and b"Terminating on time limit" in log.splitlines(),
            "observed native time-limit termination")
    require(set(native["snapshots"]) == {"initial", "endpoint"}, "closed pair of native CT snapshots")
    before, after = (native["snapshots"][k] for k in ("initial", "endpoint"))
    require((before["time"], before["cycle"], before["table"]) == (0., 0, original["table"])
            and after["time"] == float(case["target_time"]) and after["cycle"] > 0,
            "same exact archived cycle zero and selected endpoint")
    if "cycle_zero_review" in original:
        cycle_zero = json.loads(verified(inputs / "cycle-zero-review.json", original["cycle_zero_review"]))
        require(cycle_zero["schema"] == CYCLE_ZERO and cycle_zero["passed"] is True
                and cycle_zero["selection"] == case and cycle_zero["table"] == before["table"]
                and cycle_zero["diagnostics"]["cells"] == case["n"]**3
                and cycle_zero["physical_C03"] is False, "independently checked cycle-zero table")
    native_data, diagnostics, totals, tables = {}, {}, {}, {}
    for label, selection in (("initial", before), ("endpoint", after)):
        compressed = verified(workspace / (label + ".tab.gz"), selection["compressed_table"])
        raw = gzip.decompress(compressed)
        require(pin(raw) == selection["table"], "exact full original CT table")
        grid, facts = ct_endpoint(raw, case["n"], selection["time"], selection["cycle"])
        native_data[label] = grid
        diagnostics[label] = facts
        totals[label] = grid[..., :5].mean(axis=(0, 1, 2)).tolist()
        if slurm_job_id is None:
            tables[label] = export_parts(workspace, label, compressed)
        else:
            tables[label] = dict(compressed_table=pin(compressed))
    computed = difference(native_data["endpoint"], native_data["initial"])
    residual = [abs(a - b) / s
                for a, b, s in zip(totals["initial"], totals["endpoint"], initial_scales(totals["initial"]))]
    limits = plan["pass_conditions"]
    require(limits["all_material_budget_residuals_at_most"] == BUDGET_LIMIT, "the current conserved-material budget")
    checks = dict(material_budget=max(residual) <= BUDGET_LIMIT,
                  pressure_response=computed["press"] > limits["pressure_l1_change_strictly_above"],
                  strictly_above_default_pressure_floor=diagnostics["endpoint"]["min_pressure"]
                      > limits["native_minimum_pressure_strictly_above"])
    report = dict(schema=SCHEMA, origin=original, native_receipt=pin(native_bytes), time=after["time"],
                  cycle=after["cycle"], diagnostics=diagnostics, material_totals=totals,
                  normalized_material_drift=residual, component_l1_change=computed,
                  tables=tables, checks=checks, passed=all(checks.values()), physical_C03=False)
    if "coarse_origin" in case:
        require("cycle_zero_review" in original, "the finest pair requires an independent initial review")
        if report["passed"]:
            report["finest_pair"] = compare_coarser(inputs, case, native_data)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cycle-zero", action="store_true")
    args = parser.parse_args()
    evaluate = review_cycle_zero if args.cycle_zero else review
    record(args.output, evaluate(args.workspace, args.inputs))


if __name__ == "__main__":
    main()
