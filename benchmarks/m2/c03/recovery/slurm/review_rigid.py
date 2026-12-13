"""Read back one additional Newton vortex. This does not score a registered row."""
import argparse
import gzip
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from prerequisites import unpacked
from reduce import HERE, digest, read, read_physics, require, unpack
from review_c03_fields import ct_endpoint, difference, restrict, statistics
from review_c03_campaign import extract_snapshot, sha256_pin
from review_c03_accuracy import spectrum_l1
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot


def check_pins(folder, name, files):
    pins = {}
    for line in (folder / name).read_text().splitlines():
        sha, path = line.split()
        require(path in files and path not in pins and digest(folder / path) == sha, "unique Slurm input or output")
        pins[path] = sha
    require(pins.keys() == set(files), "complete Slurm receipt")
    return pins


def review(folder, ct_root, controls, half=False):
    inputs = check_pins(folder, "inputs.sha256", ["case.json", "case.py", "rigid.sbatch", "driver.gz", "runtime.gz"])
    outputs = check_pins(folder, "outputs.sha256",
                         ["inputs.sha256", "placement.txt", "run.json", "initial.gz", "trace.gz"])
    job, node, count = (folder / "placement.txt").read_text().split()
    require(job == (folder / "jobid").read_text().strip() and node in ("nnew001", "nnew002")
            and count == "32", "expected Slurm allocation")
    case = read(folder / "case.json")
    run = read(folder / "run.json")
    fixture = "periodic-orszag-tang-v1"
    cap = 6144 if half else 3072
    required = dict(fixture=fixture, n=32, motion="rigid-rest", threads=32, targets="-", matrix=None,
                    cap_count=cap, end=1., flag=controls["flag"], libm=controls["libm_sha256"], **controls["build"])
    require(controls["passed"] and all(case[k] == v for k, v in required.items())
            and all(run[k] == v for k, v in case.items())
            and unpacked(folder / "driver.gz") == case["binary_sha256"]
            and unpacked(folder / "runtime.gz") == case["libm"], "one pinned build and diagnostic")
    common = [fixture, "32", count, case["motion"]]
    flag = "--projected-initial-v1"
    args = [[flag, "initial", *common], [flag, case["flag"], "evolve", *common, "1.0", str(cap)]]
    require(len(run["commands"]) == 2, "both Slurm commands")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for i, (src, dest) in enumerate([("initial", "initial"), ("trace", "stitched")]):
            command = run["commands"][i]
            require(command["code"] == 0 and command["args"] == args[i] and command["stdout"] ==
                    unpack(folder / (src + ".gz"), work / (dest + ".txt")), "complete authenticated native stream")
        physical = read_physics(work, dict(case, profile="projected-initial-v1", audit=False), None)
        extract_snapshot(work / "stitched.txt", work / "snapshot.txt")
        cells, end = unpack_snapshot((work / "snapshot.txt").read_bytes(), 32)
        original, name, velocity = c03_origin((work / "initial.txt").read_bytes(), 32)
        require(name == fixture and end == case["end"], "matched vortex endpoint")
        grid, remap = project(cells, original, 32, 16, frame_velocity=velocity, time=end)
    require(remap["exact_source_and_target_volume"] and max(remap["normalized_conserved_error"]) <= 1e-10,
            "conservative mapped volumes")
    ref = read(HERE / "reference_accuracy_v1.json")["fixtures"][fixture]["spatial"][-1]
    path = ct_root / fixture / "ct-n128.tab.gz"
    require(ref["n"] == 128 and sha256_pin(path) == ref["compressed_table"], "frozen CT128 endpoint")
    with gzip.open(path, "rb") as stream:
        values, _ = ct_endpoint(stream, 128, end, ref["cycle"])
    ct = restrict(values, 16)
    spectra = [statistics(data, name)["resolved_spectrum"]["magnetic_energy_by_shell"] for data in (grid, ct)]
    return dict(job=job, node=node, case=case, inputs=inputs, outputs=outputs, commands=run["commands"],
                physical=physical, remap=remap, ct=ref["compressed_table"], physical_gate_evaluated=False,
                errors=difference(grid, ct), spectrum=spectrum_l1(*spectra, 16))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("ct_root", type=Path)
    parser.add_argument("controls", type=Path)
    parser.add_argument("--half-step", action="store_true")
    args = parser.parse_args()
    print(json.dumps(review(args.folder, args.ct_root, read(args.controls), args.half_step), indent=2, allow_nan=False))
