"""Apply the original matched C1 estimators to the Newton adaptive runs."""

import argparse
import gzip
import os
from pathlib import Path

import review_matched_box as original
from run_adaptive_interval import pin, read, require, save


def stage_protocol(plan, protocol):
    protocol["selections"] = {key: value for key, value in protocol["selections"].items()
                              if value["engine"] == "gadget"}
    protocol["selections"].update({name: dict(settings, engine="rust", max_log_step=plan["max_log_step"])
                                   for name, settings in plan["selections"].items()})
    for label, pair in plan["replacement_pairs"].items():
        protocol["power"]["comparisons"][label].update(pair)
    protocol["haloes"]["finest_rust_selection"] = plan["finest_rust_selection"]
    return protocol


def native_interval(run, plan, name, epoch):
    plan_pin = pin(run / "plan.json")
    runner_pin = pin(run / "run_adaptive_interval.py")
    protocol = read(run / "original-protocol.json")
    previous_job, previous_hash = "initial", protocol["rust_initial_output_sha256"]
    previous_end = plan["initial_scale_factor"]
    for index in range(1, epoch + 1):
        folder = run / name / str(index)
        row = read(folder / "receipt.json")
        job = (run / "submissions" / f"{name}-{index}").read_text().strip()
        require(job.isdecimal() and row["job_id"] == job and row["parent_job"] == previous_job
                and row["start_sha256"] == previous_hash and row["epoch"] == index
                and row["scale_start"] == previous_end and row["scale_end"] == plan["scale_factors"][index-1]
                and row["selection"] == name and row["parameters"] == plan["selections"][name]
                and row["plan"] == plan_pin and row["protocol"] == plan["original_protocol"]
                and row["runner"] == runner_pin and row["binary"] == plan["binary"]
                and row["command"]["returncode"] == 0 and row["clock"]["steps"] > 0,
                "complete native adaptive interval and exact restart chain")
        compressed = folder / "endpoint.csv.gz"
        require(pin(compressed) == row["snapshot_gzip"], "retained native compressed snapshot")
        previous_job, previous_hash, previous_end = job, row["snapshot"]["sha256"], row["scale_end"]
    return folder, row


def review_epoch(run, prior, epoch):
    plan = read(run / "plan.json")
    require(plan["schema"] == "openmhd-c1-box64-adaptive-match-v1"
            and 1 <= epoch <= len(plan["scale_factors"]), "registered adaptive epoch")
    protocol_path = run / "original-protocol.json"
    require(pin(protocol_path) == plan["original_protocol"], "original numerical gates")
    protocol = stage_protocol(plan, read(protocol_path))
    old = prior / str(epoch)
    old_review = read(old / "review.json")
    old_receipt = read(old / "receipt.json")
    require(old_receipt["review"] == pin(old / "review.json")
            and old_review["scale_factor"] == plan["scale_factors"][epoch-1]
            and old_review["scope"] == "matched", "original reference epoch review")
    output = run / "review" / str(epoch)
    output.mkdir(parents=True)
    save(output / "validation.json", protocol)
    os.link(run / "particles.csv.gz", output / "particles.csv.gz")
    intervals = {}
    for name in protocol["selections"]:
        if name in plan["selections"]:
            folder, interval = native_interval(run, plan, name, epoch)
            intervals[name] = pin(folder / "receipt.json")
            os.link(folder / "receipt.json", output / f"{name}.json")
            os.link(folder / "endpoint.csv.gz", output / f"{name}.gz")
        else:
            row = read(old / f"{name}.json")
            require(row["workflow"]["uuid"] == old_review["receipts"][name]["uuid"]
                    and row["record"]["snapshots"][epoch-1]["raw"] == old_review["receipts"][name]["raw"],
                    "same original GADGET-4 reference")
            for suffix in ("json", "gz"):
                filename = f"{name}.{suffix}"
                os.link(old / filename, output / filename)
    save(output / "review-input.json", dict(
        epoch_index=epoch, scope="matched", plan=pin(run / "plan.json"),
        job_id=os.environ["SLURM_JOB_ID"], clock_receipts=intervals,
        reference_review=old_receipt["review"], source=plan["native_source"],
        inputs={path.name: pin(path)["sha256"] for path in sorted(output.iterdir())},
    ))

    def particles(root, selection, policy, index, expected):
        if selection not in plan["selections"]:
            return original.particles_for_epoch(root, selection, policy, index, expected)
        receipt_path = root / f"{selection}.json"
        require(pin(receipt_path) == intervals[selection], "pinned adaptive receipt")
        receipt = read(receipt_path)
        raw = gzip.decompress((root / f"{selection}.gz").read_bytes())
        require(original.pin(raw) == receipt["snapshot"], "original native snapshot bytes")
        ids, masses, pos = original.csv_particles(raw)
        positions = original.ordered_positions(ids, masses, pos, policy["box_length_mpc_over_h"], expected)
        return positions, dict(job_id=receipt["job_id"], raw=receipt["snapshot"],
                               scale_factor=receipt["scale_end"])

    result = original.review(output, particles)
    result["schema"] = "openmhd-c1-adaptive-epoch-review-v1"
    save(output / "review.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("epoch", type=int)
    args = parser.parse_args()
    review_epoch(args.run, args.prior, args.epoch)
