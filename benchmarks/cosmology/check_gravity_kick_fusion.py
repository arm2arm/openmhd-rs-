"""Verify the frozen block-kick equivalence gates from three Mac replay sets."""

import argparse
import json
from pathlib import Path

import numpy as np

from replay_gravity_time_bins import PLAN, compare, pin, read_particles, require, save


FREEZE = Path(__file__).with_name("gravity_kick_fusion_freeze.json")
SCHEDULES = ("shared", "block", "block_half")


def read_receipt(root, label, window, limits, plan_pin):
    directory = root / f"replay-{label}"
    receipt = json.loads((directory / "comparison.json").read_bytes())
    require(receipt["label"] == label and receipt["input"] == window["input"]
            and receipt["plan"] == plan_pin and receipt["limits"] == limits,
            f"{directory}: registered replay")
    require(receipt["passed"], f"{directory}: physical gate")
    return directory, receipt


def check_window(label, window, plan, adaptive_limits, roots):
    directories, receipts = zip(*(read_receipt(root, label, window, plan["limits"], pin(PLAN))
                                  for root in roots))
    baseline, reuse, fused = receipts
    require(all((r["platform"], r["numpy"]) == (baseline["platform"], baseline["numpy"])
                for r in receipts), "same replay platform and NumPy version")

    equivalence = {}
    for schedule in SCHEDULES:
        old, cached, combined = (receipt["cases"][schedule] for receipt in receipts)
        metadata = ("snapshots", "configuration")
        for key in (*metadata, "endpoint", "block_clock"):
            require(cached[key] == old[key], f"{label}/{schedule}: reuse bytes for {key}")
        if schedule == "shared":
            for key in (*metadata, "endpoint", "block_clock"):
                require(combined[key] == old[key], f"{label}/{schedule}: fused bytes for {key}")
            continue
        require(all(combined[key] == old[key] for key in metadata)
                and [step["particles"] for step in combined["history"]]
                == [step["particles"] for step in old["history"]],
                f"{label}/{schedule}: fused epochs, parameters and bin populations")

        arrays = []
        for directory, receipt in ((directories[0], old), (directories[2], combined)):
            endpoint = directory / schedule / "native/particles-0001.csv"
            require(pin(endpoint) == receipt["endpoint"], f"{endpoint}: endpoint bytes match replay")
            arrays.append(read_particles(endpoint, window, window["end"]))
        reference, candidate = arrays
        require(all(np.array_equal(reference[field], candidate[field]) for field in ("id", "mass")),
                f"{label}/{schedule}: identical particle IDs and masses")
        metrics = compare(candidate, reference, window["length_mpc_over_h"],
                          plan["force"]["softening_comoving_mpc_over_h"])
        require(all(metrics[key] <= bound for key, bound in adaptive_limits.items()),
                f"{label}/{schedule}: fused endpoint equivalence: {metrics}")
        equivalence[schedule] = metrics

    stages = ("pr92", "reuse", "fused")
    return {
        "input": window["input"],
        "platform": baseline["platform"],
        "numpy": baseline["numpy"],
        "stages": {
            stage: {
                "binary": receipt["binary"],
                "metrics_vs_shared": receipt["metrics"],
                "wall_seconds": {name: case["wall_seconds"] for name, case in receipt["cases"].items()},
                "scheduled_pair_kicks": {
                    name: sum(sum(row["pair_kicks"]) for row in receipt["cases"][name]["history"])
                    for name in SCHEDULES if name != "shared"
                },
            }
            for stage, receipt in zip(stages, receipts)
        },
        "reuse_outputs_byte_identical": True,
        "fused_shared_outputs_byte_identical": True,
        "fused_metrics_vs_pr92": equivalence,
    }


def verify(roots, output):
    plan = json.loads(PLAN.read_bytes())
    freeze = json.loads(FREEZE.read_bytes())
    require(freeze["schema"] == "openmhd-gravity-kick-fusion-freeze-v1"
            and all(freeze["shared_clock_gate"][key] == value for key, value in plan["limits"].items()),
            "same frozen physical limits")
    adaptive = freeze["same_schedule_gate"]["reuse_and_fusion_adaptive"]
    keys = ("position_rms_over_softening", "relative_velocity_rms")
    records = {label: check_window(label, window, plan, {key: adaptive[key] for key in keys}, roots)
               for label, window in plan["windows"].items()}
    save(output, {"schema": "openmhd-gravity-kick-fusion-results-v1", "freeze": pin(FREEZE),
                  "windows": records, "passed": True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pr92", "reuse", "fused", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    verify((args.pr92, args.reuse, args.fused), args.output)
