"""Check both screened profiles at a real closed standing-wave restart."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

from evolution_inputs import COMPACT_MESH_SCALED_RESIDUAL
from stitch_residual_segments import stitch

stage, prior_binary = map(Path, sys.argv[1:])
executable = stage / "target/release/examples/m2c-alfven"
catalog = stage / "catalog.txt"
result = stage / "checkpoint-controls-v2"
result.mkdir(exist_ok=False)


def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


if pin(prior_binary)["sha256"] != "f327029907173b108f8c49b7955717b1b76cefeb0ad0ba3bd6f841c59f7bdc42":
    raise ValueError("the prior Newton binary changed")
if pin(catalog)["sha256"] != "039dc1373f386902d5ff9b3f3bd5ecb0d7634e3a12684f79dec69ab56bead3b5":
    raise ValueError("the published standing-wave catalog changed")

witness = {}
wave_args = ["standing", str(catalog), "4", "128"]


def run(label, binary, mode, tail=(), wave_arguments=wave_args, expected_error=None):
    cmd = [binary, mode, *wave_arguments, *tail]
    stdout, stderr = (result / (label + "." + suffix) for suffix in ("stdout", "stderr"))
    start = time.monotonic()
    with stdout.open("xb") as out, stderr.open("xb") as err:
        code = subprocess.run(cmd, stdout=out, stderr=err, timeout=120).returncode
    elapsed = time.monotonic() - start
    witness[label] = dict(
        mode=mode, returncode=code, stdout=pin(stdout), stderr=pin(stderr),
        elapsed_seconds=elapsed, executable=pin(binary),
    )
    if expected_error is None:
        if code != 0:
            raise ValueError("failed native control " + label)
    elif code == 0 or expected_error.encode() not in stderr.read_bytes():
        raise ValueError("checkpoint rejection did not reach the stated invariant " + label)
    return stdout, stderr


full, _ = run("scaled-full", executable, "evolve-compact-cell-averages-mesh-scaled-residual-v1")
if pin(full)["sha256"] != "c3230b5ac69e2196b966fd28c76705bba9a6d4c8169d6892135622d49404a3b3":
    raise ValueError("the full standing wave differs from the prior independently reviewed trace")
start_file, end_file = (result / name for name in ("scaled-47.bin", "scaled-end.bin"))
a = run("scaled-first", executable, "evolve-mesh-scaled-residual-segment-v1",
        ("47", start_file)) + (start_file,)
b = run("scaled-second", executable, "resume-mesh-scaled-residual-segment-v1",
        ("81", start_file, end_file)) + (end_file,)
case = dict(n=8, wave="standing", motion="fixed", mesh="regular", threads=4,
            cap_count=128, face_reconstruction=COMPACT_MESH_SCALED_RESIDUAL)
stitched_file = result / "stitched.stdout"
stitched = stitch(case, [a, b], stitched_file)
if stitched["accepted_steps"] != 128 or pin(stitched_file) != pin(full):
    raise ValueError("segmented and uninterrupted standing-wave trace differ")

prior_first = result / "prior-first.bin"
compat_first = result / "compat-first.bin"
prior_second = result / "prior-second.bin"
compat_second = result / "compat-second.bin"
old_start, _ = run("prior-first", prior_binary, "evolve-residual-segment-v1", ("2", prior_first))
new_start, _ = run("compat-first", executable, "evolve-residual-segment-v1", ("2", compat_first))
old_resume, _ = run("prior-second", prior_binary, "resume-residual-segment-v1",
                    ("2", prior_first, prior_second))
new_resume, _ = run("compat-second", executable, "resume-residual-segment-v1",
                    ("2", compat_first, compat_second))
for x, y in ((old_start, new_start), (old_resume, new_resume)):
    if pin(x) != pin(y):
        raise ValueError("legacy scientific trace changed")

error = "checkpoint belongs to a different residual wave case"
for label, mode, state, args, expected in (
    ("scaled-rejects-legacy", "resume-mesh-scaled-residual-segment-v1", compat_first, wave_args, error),
    ("legacy-rejects-scaled", "resume-residual-segment-v1", start_file, wave_args, error),
    ("scaled-rejects-cap-change", "resume-mesh-scaled-residual-segment-v1", start_file, [*wave_args[:3], "256"], error),
    ("legacy-rejects-other-build", "resume-residual-segment-v1", prior_first, wave_args,
     "3D restart source or executable fingerprint mismatch"),
):
    destination = result / (label + ".bin")
    run(label, executable, mode, ("2", state, destination), args, expected)
    if destination.exists():
        raise ValueError("rejected case created a checkpoint")

proof = dict(schema="openmhd-c02-mesh-scaled-segment-control-v1", case=case, passed=True,
             uninterrupted=pin(full), stitched=stitched, native_commands=witness,
             legacy_scientific_trace_unchanged=True, incompatible_checkpoint_controls=4,
             new_executable=pin(executable), prior_executable=pin(prior_binary),
             catalog=pin(catalog), compiled_sources=pin(stage/"compiled-sources.sha256"), whole_C02=False)
with (result/"verification.json").open("x") as stream:
    json.dump(proof, stream, sort_keys=True, indent=2, allow_nan=False)
    stream.write("\n")
print("Scaled restart matched", stitched["accepted_steps"], "steps",
      stitched["bytes"], "bytes", stitched["sha256"])
