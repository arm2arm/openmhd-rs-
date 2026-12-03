"""Review the two native CT tables directly in their REANA workflow workspace."""

import argparse
import gzip
import json
from pathlib import Path
from uuid import UUID

from reference import EVOLUTION, pin, record, verified
from review_c03_fields import ct_endpoint, difference
from review_evolution import initial_scales
from review_initial import BUDGET_LIMIT, require


SCHEMA = "openmhd-c03-ct-workspace-review-v1"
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


def review(workspace, inputs):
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
    require(original["selection"] == case and str(UUID(original["workflow"])) == original["workflow"],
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
    native_data, diagnostics, totals, tables = {}, {}, {}, {}
    for label, selection in (("initial", before), ("endpoint", after)):
        compressed = verified(workspace / (label + ".tab.gz"), selection["compressed_table"])
        raw = gzip.decompress(compressed)
        require(pin(raw) == selection["table"], "exact full original CT table")
        grid, facts = ct_endpoint(raw, case["n"], selection["time"], selection["cycle"])
        native_data[label] = grid
        diagnostics[label] = facts
        totals[label] = grid[..., :5].mean(axis=(0, 1, 2)).tolist()
        tables[label] = export_parts(workspace, label, compressed)
    computed = difference(native_data["endpoint"], native_data["initial"])
    residual = [abs(a - b) / s
                for a, b, s in zip(totals["initial"], totals["endpoint"], initial_scales(totals["initial"]))]
    limits = plan["pass_conditions"]
    require(limits["all_material_budget_residuals_at_most"] == BUDGET_LIMIT, "the current conserved-material budget")
    checks = dict(material_budget=max(residual) <= BUDGET_LIMIT,
                  pressure_response=computed["press"] > limits["pressure_l1_change_strictly_above"],
                  strictly_above_default_pressure_floor=diagnostics["endpoint"]["min_pressure"]
                      > limits["native_minimum_pressure_strictly_above"])
    return dict(schema=SCHEMA, origin=original, native_receipt=pin(native_bytes), time=after["time"],
                cycle=after["cycle"], diagnostics=diagnostics, material_totals=totals,
                normalized_material_drift=residual, component_l1_change=computed,
                tables=tables, checks=checks, passed=all(checks.values()), physical_C03=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    record(args.output, review(args.workspace, args.inputs))


if __name__ == "__main__":
    main()
