"""Replay a captured fixed standing wave on the published regular catalog."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
from collections import Counter

from diagnose_harmonic import consume_stages, measure_snapshot
from review_evolution import RawLines, header, measure, reference_positions


def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


root, raw, timing_file, result = map(Path, sys.argv[1:])
case = json.loads((root / "case.json").read_bytes())
prior = json.loads((root / "prior.json").read_bytes())
timing = json.loads(timing_file.read_bytes())
if timing["returncode"] != 0:
    raise ValueError("the native command did not finish")
original, velocity = reference_positions(root, case)
raw_pin = pin(raw)
counts = Counter()
iterations = []
compressed = result.with_name("native.gz")
with raw.open("rb") as source, compressed.open("xb") as out:
    with gzip.GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as zipped:
        for line in source:
            words = line.split()
            if not words:
                raise ValueError("empty native record")
            tag = words[0].decode("ascii")
            counts[tag] += 1
            if tag == "STAGE":
                iterations.append(int(words[3]))
            zipped.write(line)
native = dict(stdout_sha256=raw_pin["sha256"], native_stdout_bytes=raw_pin["bytes"], counts=counts)
with compressed.open("rb") as file:
    report = measure(file, case, native, original, velocity, min(case["threads"], 4))
with gzip.open(compressed, "rb") as file:
    stream = RawLines(file)
    header(stream.line(), case, 1)
    initial = measure_snapshot(stream, report["initial"], 1)
    fallbacks = consume_stages(stream, case, report["final"]["step"])
    final = measure_snapshot(stream, report["final"], 1)
    stream.finish(native)
if fallbacks != report["extrema"]["quadratic_face_fallbacks"] or len(iterations) != report["heun_stages"]:
    raise ValueError("stage and face reconstruction counts differ between replays")
delta = {
    "magnetic_L1_relative": report["final"]["B_L1_over_amplitude"] - prior["magnetic_L1_relative"],
    "magnetic_phase_radians": final["magnetic"]["phase_radians"] - prior["magnetic_phase_radians"],
}
matching = all(abs(error) <= 1e-9 for error in delta.values())
value = dict(
    schema="openmhd-c02-fourier-full-period-review-v1",
    case=case, native=native, compressed=pin(compressed), timing=timing,
    prior=prior, agreement_with_prior=matching, difference=delta,
    initial_mode=initial, final_mode=final,
    physical=report, cg_iterations=dict(total=sum(iterations), maximum=max(iterations)),
)
with result.open("x") as stream:
    json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
    stream.write("\n")
print(report["passed"], report["final"]["B_L1_over_amplitude"], delta, sum(iterations), timing)
raise SystemExit(0 if report["passed"] and matching else 1)
