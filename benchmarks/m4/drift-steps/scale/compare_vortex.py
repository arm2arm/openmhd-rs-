"""Compare archived global Drift and, if supplied, a full local endpoint on the same grid."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
C03 = ROOT / "benchmarks/m2/c03"
DRIFT = ROOT / "tests/reference/m2_c03_recovery/bdeda42e1f"
sys.path[:0] = [str(d) for d in (HERE.parent, C03, C03 / "athena", C03.parent / "alfven",
                                  ROOT / "scripts")]

from case import digest, require
from compare import measure
from continue_local import BINARY, MATH, SOURCE, check_segment, events
from review_c03_accuracy import finite_norms, spectrum_l1
from review_c03_fields import ct_endpoint, difference, restrict, statistics
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot

FIXTURE = "periodic-orszag-tang-v1"
FREEZE = "9f39fc1d5c6feaaa4d70553b8cf847058976fbd7079389fc56c56525203d8771"
GLOBAL_TRACE = {
    "fixed": "e34ed15fe714c59bfcfb7f0b030d019962ab04337a034af0191d05b4f9590e94",
    "rigid-rest": "13b6039bfb4ee88bfa989a606bf01402efaaa64870ff574177cfe88785cf1669",
}


def table(left, right, gate):
    errors = finite_norms(difference(left, right))
    shells = [statistics(grid, FIXTURE)["resolved_spectrum"]["magnetic_energy_by_shell"]
              for grid in (left, right)]
    errors["spectrum"] = spectrum_l1(*shells, gate["comparison_n"])
    limits = dict(gate["field_limits"], spectrum=gate["magnetic_spectrum_limit"])
    require(errors.keys() == limits.keys() and len(errors) == 13, "field inventory")
    return {key: dict(value=errors[key], limit=v, passed=errors[key] <= v)
            for key, v in limits.items()}


def remap(raw, original, frame):
    at = raw.index(b"\nC03_SNAPSHOT ") + 1
    cells, time = unpack_snapshot(raw[at:], 64)
    require(time == 1, "vortex time")
    grid, coverage = project(cells, original, 64, 16, frame_velocity=frame, time=time)
    coverage["snapshot_sha256"] = hashlib.sha256(raw[at:]).hexdigest()
    return grid, coverage


def references(folder, frame, result):
    require(digest(C03 / "freeze_v1.json") == FREEZE, "frozen C03 criteria")
    freeze = json.loads((C03 / "freeze_v1.json").read_bytes())
    gate = freeze["limits"]["accuracy"][FIXTURE]
    pin = freeze["reference_accuracy"]
    require(digest(ROOT / pin["path"]) == pin["sha256"], "reference accuracy")
    reference = json.loads((ROOT / pin["path"]).read_bytes())["fixtures"][FIXTURE]
    final = reference["spatial"][-1]
    ct = folder / "ct128.gz"
    require(final["n"] == 128 and digest(ct) == final["compressed_table"]["sha256"], "CT128")
    with gzip.open(ct, "rb") as stream:
        native, diagnostics = ct_endpoint(stream, 128, reference["time"], final["cycle"])
    ct_grid = restrict(native, 16)
    key = "vortex-n64-" + ("fixed" if frame == "fixed" else "rigid")
    source = DRIFT / (key + ".json.gz")
    outcome = json.loads((DRIFT / "outcome.json").read_bytes())
    require(digest(source) == outcome["evidence_sha256"][source.name], "Drift archive")
    saved = json.loads(gzip.decompress(source.read_bytes()))
    path = folder / frame
    require(saved["case"]["motion"] == frame and saved["case"]["cap_count"] == 6144
            and digest(path / "trace.gz") == GLOBAL_TRACE[frame], "shared-step reference")
    initial = gzip.decompress((path / "initial.gz").read_bytes())
    require(hashlib.sha256(initial).hexdigest() == saved["commands"][0]["stdout"], "initial mesh")
    original, fixture, velocity = c03_origin(initial, 64)
    require(fixture == FIXTURE, "registered vortex")
    grid, coverage = remap(gzip.decompress((path / "trace.gz").read_bytes()), original, velocity)
    previous = saved["measurement"]
    require(coverage["snapshot_sha256"] == previous["coverage"]["snapshot_sha256"],
            "registered global snapshot")
    scores = table(grid, ct_grid, gate)
    expected = dict(previous["voronoi_to_finest_ct_l1"],
                    spectrum=previous["reference_accuracy"]["spectrum"]["error"])
    for field, measured in scores.items():
        require(math.isclose(measured["value"], expected[field], rel_tol=1e-12, abs_tol=1e-15)
                and measured["passed"], "global reproduction " + field)
    result.update(ct=diagnostics, global_coverage=coverage, global_ct=scores)
    return gate, original, velocity, grid, ct_grid


def local_trace(folder, frame):
    progress = json.loads((folder / "progress.json").read_bytes())
    preflight = json.loads((folder / "result.json").read_bytes())
    config = progress["config"]
    require(progress["preflight"] == digest(folder / "result.json") and preflight["config"] == config
            and config["binary_sha256"] == BINARY and config["math_sha256"] == MATH
            and config["source"] == SOURCE and config["frame"] == frame, "local release")
    prior = folder / "direct"
    parent = digest(prior)
    trace = prior.with_suffix(".trace")
    rows = []
    require(preflight["restart_equal"] and parent == preflight["commands"][0]["checkpoint"]
            and parent == digest(folder / "resumed") and digest(trace) == preflight["commands"][0]["trace"]
            and not events(trace, rows) and len(rows) == 16, "preflight identity")
    parts = [trace.read_bytes()]
    segments = progress["segments"]
    require(bool(segments), "missing segments")
    for i, record in enumerate(segments):
        path = folder / f"checkpoint-{i:04d}"
        actual = check_segment(path, len(rows), parent, rows)
        require(all(record[k] == v for k, v in actual.items())
                and actual["finished"] == (i == len(segments)-1), "checkpoint chain")
        require(record["args"] == ["./driver", "--projected-initial-v1", "--cartesian-drift-hlld-v1",
                                    "--mhd-local-steps-v1", "resume", FIXTURE, "64", "32", frame,
                                    "1.0", "384", "512", prior.name, path.name], "resume command")
        parts.append(path.with_suffix(".trace").read_bytes())
        prior, parent = path, actual["checkpoint"]
    return b"".join(parts), parent


def score(frame, folder, local=None):
    result = dict(frame=frame, freeze=FREEZE, local_evaluated=local is not None)
    gate, original, velocity, global_grid, ct_grid = references(folder, frame, result)
    if local is None:
        return result

    raw, checkpoint = local_trace(local, frame)
    job = dict(mode="cfl", motion=frame, fixture=FIXTURE, n=64, threads=32, end=1., count=384)
    measured, _ = measure(job, raw)
    intervals = measured.pop("intervals")
    measured.update(syncs=len(intervals), mixed_fraction=measured["mixed_intervals"]/len(intervals))
    grid, coverage = remap(raw, original, velocity)
    result.update(final_checkpoint=checkpoint, events_sha256=hashlib.sha256(raw).hexdigest(),
                  local_coverage=coverage, diagnostics=measured,
                  local_global=table(grid, global_grid, gate), local_ct=table(grid, ct_grid, gate))
    result["passed"] = (measured["divergence"]["face_limited"] <= 0.1
                        and all(row["passed"] for group in ("local_ct", "local_global", "global_ct")
                                for row in result[group].values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", choices=("fixed", "rigid-rest"))
    parser.add_argument("reference", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--local", type=Path, help="directory with the complete local checkpoint chain")
    args = parser.parse_args()
    report = score(args.frame, args.reference, args.local)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return 0 if args.local is None or report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
