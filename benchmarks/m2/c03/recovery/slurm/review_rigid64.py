"""Audit a 32-thread Newton vortex against the corresponding 8-thread REANA release."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from prerequisites import unpacked
from probes import probes
from reduce import DIVERGENCE, accuracy, digest, read, read_physics, require, unpack
from review_rigid import check_pins
from segments import verify_list
from selection import check


def payload(path):
    """Digest every byte after the thread-dependent native header."""
    state = hashlib.sha256()
    with gzip.open(path, "rb") as stream:
        header = stream.readline()
        for block in iter(lambda: stream.read(1024 ** 2), b""):
            state.update(block)
    return dict(header=header.decode().rstrip(), sha256=state.hexdigest())


def review(folder, ct_root, controls):
    selection = check(controls)
    root = folder.parent
    inputs = check_pins(folder, "inputs.sha256", [
        "case.json", "case.py", "driver.gz", "runtime.gz", "readers.zip", "prefix.py",
        "rigid64.sbatch", "reference.json", "reference.gz",
    ])
    outputs = check_pins(folder, "outputs.sha256", [
        "inputs.sha256", "placement.txt", "team-32/result.json", "run.json", "initial.gz", "trace.gz",
    ])
    job, node, count = (folder / "placement.txt").read_text().split()
    require(job == (folder / "jobid").read_text().strip() and node in ("nnew001", "nnew002")
            and count == "32", "expected Slurm allocation")
    case = read(folder / "case.json")
    run = read(folder / "run.json")
    fixture, key = "periodic-orszag-tang-v1", "vortex-n64-rigid"
    base = root / ("rec-" + key)
    original = read(base / "stage/case.json")
    required = dict(fixture=fixture, n=64, motion="rigid-rest", threads=8, targets="-", matrix=key,
                    cap_count=6144, end=1., flag=controls["flag"], libm=controls["libm_sha256"],
                    segment_steps=selection["segment_steps"], name=base.name, **controls["build"])
    label = controls["flag"].removeprefix("--cartesian-").removesuffix("-hlld-v1")
    require(original == required and case == dict(original, threads=32, name="rigid64-" + label)
            and all(run[k] == v for k, v in case.items())
            and unpacked(folder / "driver.gz") == case["binary_sha256"]
            and unpacked(folder / "runtime.gz") == case["libm"], "one pinned build and diagnostic")
    for name in ("case.py", "readers.zip", "driver.gz", "runtime.gz"):
        require(digest(base / "stage" / name) == read(base / "spec.json")["inputs"][name] == inputs[name],
                "same release files as REANA")
    for name in ("prefix.py", "rigid64.sbatch"):
        require(digest(Path(__file__).with_name(name)) == inputs[name], "pinned comparison and batch script")

    reference = root / ("rate-" + key) / "state/outputs"
    verified = probes(root, steps=32)["cases"][key]
    require(digest(reference / "run.json") == inputs["reference.json"]
            and digest(reference / "trace.gz") == inputs["reference.gz"], "same REANA timing files")
    native = read(folder / "team-32/result.json")
    command, = read(folder / "reference.json")["commands"]
    args = command["args"].copy()
    args[5] = count
    with gzip.open(folder / "reference.gz", "rb") as stream:
        words = stream.readline().split()
        words[3] = count.encode()
        prefix = b" ".join(words) + b"\n" + stream.read()
    require(native["job"] == job and native["node"] == node and native["args"] == args
            and native["source"] == case["source"] and native["driver"] == case["binary_sha256"]
            and native["identical_except_thread_count"] and native["reference"] == verified["trace"]
            and native["checkpoint"] == verified["checkpoint"]
            and native["native"] == hashlib.sha256(prefix).hexdigest(), "paired prefix and checkpoint")

    model = dict(case, profile="projected-initial-v1", audit=False, program_sha256=case["binary_sha256"])
    initial = ["--projected-initial-v1", "initial", fixture, "64", count, "rigid-rest"]
    require(len(run["commands"]) == 2, "initialization and segmented evolution")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for cmd, expected, src, dest in zip(run["commands"], (initial, None), ("initial", "trace"),
                                             ("initial", "stitched")):
            require(cmd["code"] == 0 and cmd["args"] == expected and cmd["stdout"] ==
                    unpack(folder / (src + ".gz"), work / (dest + ".txt")), "complete native stream")
        trace = work / "stitched.txt"
        with trace.open("rb") as stream:
            require(stream.read(len(prefix)) == prefix, "full run starts with the paired prefix")
        verify_list(case, run["segments"], trace)
        physical = read_physics(work, model, None)
        measurement = accuracy(work, model, ct_root)
    divergence = physical["endpoint"]["dimensionless_divergence_rms"]["face_limited"] <= DIVERGENCE[fixture]
    return dict(schema="openmhd-c03-newton-rigid64-v1", registered_row=False, job=job, node=node,
                case=case, inputs=inputs, outputs=outputs, paired_prefix=native, reference=verified,
                commands=run["commands"], segments=run["segments"], physical=physical,
                payloads={k: payload(folder / (k + ".gz")) for k in ("initial", "trace")},
                divergence_passed=divergence, measurement=measurement,
                diagnostic_passed=physical["passed"] and divergence and measurement["reference_accuracy"]["passed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("ct_root", type=Path)
    parser.add_argument("controls", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.folder, args.ct_root, read(args.controls)), indent=2, allow_nan=False))
