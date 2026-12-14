"""Finish the independent review of an existing B01 trace in a separate directory.

Run from a fresh copy of the sealed inputs with the original native
directory available read-only. Copy the capture after preflight. No solver
runs. The native workflow and the review allocation remain distinct.
"""
import argparse
import os
from pathlib import Path
import time

from checkpoint_pair_data import file_pin
from checkpoint_window_case import capture
from review_boost import checkpoint_workflow_id
from review_checkpoint_window import SCHEMA, measure
from review_evolution import RawLines
from review_initial import require
from slurm_b01_window import closure, read, write


def recover(native_dir, original_job, raw_sha, checkpoint_sha):
    job = os.environ["SLURM_JOB_ID"]
    plan_path = Path("review-plan.json")
    plan = read(plan_path)
    case = read(Path("case.json"))
    parent, prior, original = closure(plan, case)
    require(native_dir.name == original_job and native_dir.resolve() != Path.cwd(),
            "separate original native directory")
    for name in ("job.id", "result.json", "checkpoint.json", "checkpoint.bin"):
        with Path(name).open("xb") as target:
            target.write((native_dir / name).read_bytes())
    Path("stdout.raw").symlink_to((native_dir / "stdout.raw").resolve(strict=True))
    workers = plan["workers"]
    require(job != original_job and Path("job.id").read_text().strip() == original_job
            and int(os.environ["SLURM_NTASKS"]) == 1
            and int(os.environ["SLURM_CPUS_PER_TASK"]) == len(os.sched_getaffinity(0)) == workers,
            "separate review allocation and pinned worker count")
    workflow = checkpoint_workflow_id("slurm/" + original_job)
    native = read(Path("result.json"))
    captured = read(Path("checkpoint.json"))
    checkpoint = Path("checkpoint.bin")
    require(native["workflow"] == workflow and native["stdout_sha256"] == raw_sha
            and native["native_stdout_bytes"] == Path("stdout.raw").stat().st_size
            and captured["complete"] is True and capture(case, native) == captured
            and captured["checkpoint"] == file_pin(checkpoint)
            and captured["checkpoint"]["sha256"] == checkpoint_sha,
            "original complete native stream and binary endpoint")
    start = time.monotonic()
    with Path("stdout.raw").open("rb") as stream:
        data = measure(RawLines(stream), native, Path("catalog.txt").read_bytes(),
                       checkpoint.read_bytes(), workers, parent, prior, capture_boost_endpoints=True,
                       reuse_vertex_supports=plan.get("reuse_vertex_supports", False), original_parent=original)
    require((data["intervals"], data["checkpoint"]["sha256"])
            == (captured["intervals"], checkpoint_sha), "reconstructed intervals and checkpoint")
    review = dict(schema=SCHEMA, passed=True, whole_C02=False, case=case, workflow=workflow,
                  raw_sha256=raw_sha, review_seconds=time.monotonic()-start,
                  input_plan_sha256=file_pin(plan_path)["sha256"], **data)
    if prior is not None:
        review["parent_review_sha256"] = plan["parent"]["review"]["sha256"]
    write(Path("review.json"), review)
    verified = dict(workflow=workflow, plan=file_pin(plan_path), native=file_pin(Path("result.json")),
                    capture=file_pin(Path("checkpoint.json")), review=file_pin(Path("review.json")),
                    checkpoint=file_pin(checkpoint), passed=True, whole_B01=False, whole_C02=False)
    write(Path("verified.json"), verified)
    write(Path("recovery.json"), dict(native_job=original_job, review_job=job, native_rerun=False,
                                      reader=file_pin(Path("review_checkpoint_window.py")),
                                      verified=file_pin(Path("verified.json")), inputs=verified))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native_dir", type=Path)
    cli.add_argument("original_job")
    cli.add_argument("raw_sha256")
    cli.add_argument("checkpoint_sha256")
    args = cli.parse_args()
    recover(args.native_dir, args.original_job, args.raw_sha256, args.checkpoint_sha256)
