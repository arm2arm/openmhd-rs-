"""Verify linked segment workflows, then measure their continuous C02 period."""

import argparse
import gzip
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from evolution_inputs import require, sha, verify_selection
from evolution_segments import invocation, verify_previous
from review_evolution import measure, period_workflows, read, reference_positions, verify_capture, verify_parts
from stitch_residual_segments import receipt, stitch


def review_segment(directory, case, previous, raw):
    inputs, outputs = directory / "inputs", directory / "outputs"
    request_inputs = ["evolution_segments.py", "segment.json"]
    if previous is not None:
        request_inputs.append("previous.bin")
    uid, service, native = verify_capture(inputs, outputs, case, request_inputs)
    require(read(inputs / "case.json") == case and
            sha((inputs / "evolution_segments.py").read_bytes()) == case["segment_runner"],
            "same frozen wave selection and segment runner")
    verify_selection(case, (inputs / "catalog.txt").read_bytes(),
                     (inputs / "catalog.json").read_bytes(), (inputs / "mesh-index.json").read_bytes())
    request = read(inputs / "segment.json")
    require(request["previous"] == previous and native["segment"] == request
            and native["segment_args"] == invocation(case, request), "segment invocation or parent workflow")
    verify_previous(inputs, previous)
    stderr, checkpoint = outputs / "stderr.txt", outputs / "checkpoint.bin"
    marker = receipt(stderr.read_bytes())
    start = previous["step"] if previous is not None else 0
    count = marker["last"] - marker["first"]
    require(marker["first"] == start and (count <= request["steps"] if marker["finished"]
            else count == request["steps"]), "native segment accepted-step count")
    with checkpoint.open("rb") as stream:
        verify_parts(stream, native["checkpoint_parts"], "checkpoint")
    with (outputs / "stdout.gz").open("rb") as compressed, raw.open("xb") as dest:
        verify_parts(compressed, native["parts"], "stdout")
        with gzip.GzipFile(fileobj=compressed) as stream:
            shutil.copyfileobj(stream, dest)
    next_checkpoint = dict(workflow=uid, step=marker["last"], bytes=marker["size"], sha256=marker["digest"])
    origin = dict(workflow=uid, result=service["outputs"]["result.json"], request=request)
    return (raw, stderr, checkpoint), native, origin, next_checkpoint


def review(segments, workers, *, slurm_from=None):
    require(segments, "at least one finished original segment workflow")
    mixed = slurm_from is not None
    require(not mixed or type(slurm_from) is int and 0 <= slurm_from < len(segments),
            "first Slurm segment index")
    if mixed:
        from slurm_residual_segments import review_slurm_capture, slurm_identity

    inputs = segments[0] if slurm_from == 0 else segments[0] / "inputs"
    case = read(inputs / "case.json")
    original, velocity = reference_positions(inputs, case)
    previous = None
    origins, receipts, parts = [], [], []
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        for i, directory in enumerate(segments):
            if mixed and i >= slurm_from:
                part, native, origin = review_slurm_capture(directory, case, previous)
                marker = receipt(part[1].read_bytes())
                previous = dict(slurm=origin["slurm"], step=marker["last"], bytes=marker["size"], sha256=marker["digest"])
            else:
                part, native, origin, previous = review_segment(directory, case, previous, work / f"{i:04d}.raw")
            parts.append(part)
            receipts.append(native)
            origins.append(origin)
        identifiers = {slurm_identity(o["slurm"]) if "slurm" in o else o["workflow"] for o in origins}
        require(len(identifiers) == len(segments), "distinct original segment allocations")
        combined = work / "complete.raw"
        assembled = stitch(case, parts, combined)
        for proof, native in zip(assembled["segments"], receipts):
            require(proof["stdout_sha256"] == native["stdout_sha256"]
                    and proof["stdout_bytes"] == native["native_stdout_bytes"]
                    and proof["counts"] == native["counts"], "native segment trace identity")
        raw = dict(stdout_sha256=assembled["sha256"], native_stdout_bytes=assembled["bytes"], counts=assembled["counts"])
        zipped = work / "complete.gz"
        with combined.open("rb") as stream, gzip.open(zipped, "wb", compresslevel=1) as dest:
            shutil.copyfileobj(stream, dest)
        with zipped.open("rb") as stream:
            science = measure(stream, case, raw, original, velocity, workers)
    schema = "m2c-segmented-full-period-wave-v2" if mixed else "m2c-segmented-full-period-wave-v1"
    report = dict(schema=schema, case=case, segments=origins, assembled=assembled, **science)
    if mixed:
        period_workflows(report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("segments", nargs="+", type=Path)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--slurm-from", type=int, help="zero-based index of the first Slurm case directory")
    args = parser.parse_args()
    report = review(args.segments, args.workers, slurm_from=args.slurm_from)
    with args.result.open("x") as dest:
        json.dump(report, dest, sort_keys=True, indent=2, allow_nan=False)
        dest.write("\n")
    raise SystemExit(0 if report["passed"] else 1)
