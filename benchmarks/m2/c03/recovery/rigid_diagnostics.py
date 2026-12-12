"""Measure non-registered 32³ rigid-rest diagnostics on the 16³ comparison grid."""
import argparse
import gzip
import json
from pathlib import Path
import tempfile

from prerequisites import verify
from reduce import HERE, read, require, review
from review_c03_accuracy import spectrum_l1
from review_c03_campaign import extract_snapshot, sha256_pin
from review_c03_fields import ct_endpoint, difference, restrict, statistics
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot
from vortex_modes import FIXTURE, modes


def measure(directory, ct_root, controls):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        report = review(directory, work, controls["build"], controls)
        case = report["case"]
        require(case["matrix"] is None and case["n"] == 32 and case["motion"] == "rigid-rest"
                and report["passed"], "complete 32³ diagnostic with physical checks")
        extract_snapshot(work / "stitched.txt", work / "snapshot")
        cells, end = unpack_snapshot((work / "snapshot").read_bytes(), 32)
        original, fixture, velocity = c03_origin((work / "initial.txt").read_bytes(), 32)
        require(fixture == case["fixture"] and end == case["end"], "same fixture and terminal time")
        grid, remap = project(cells, original, 32, 16, frame_velocity=velocity, time=end)
    require(remap["exact_source_and_target_volume"] and max(remap["normalized_conserved_error"]) <= 1e-10,
            "conservative mapped volumes")
    ref = read(HERE / "reference_accuracy_v1.json")["fixtures"][fixture]["spatial"][-1]
    path = ct_root / fixture / "ct-n128.tab.gz"
    require(ref["n"] == 128 and sha256_pin(path) == ref["compressed_table"], "frozen CT128 endpoint")
    with gzip.open(path, "rb") as stream:
        values, _ = ct_endpoint(stream, 128, end, ref["cycle"])
    ct = restrict(values, 16)
    spectra = [statistics(data, fixture)["resolved_spectrum"]["magnetic_energy_by_shell"] for data in (grid, ct)]
    report.update(remap=remap, ct=ref["compressed_table"], accuracy_gate_evaluated=False,
                  errors=difference(grid, ct), spectrum=spectrum_l1(*spectra, 16))
    if fixture == FIXTURE:
        report["squared_error"] = modes(grid, ct)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("ct_root", type=Path)
    args = parser.parse_args()
    prior = verify(args.campaign)
    require(prior["passed"], "wave and restart controls")
    reports = {key: measure(args.campaign / f"diag-{key}-n32-rigid-rest", args.ct_root, prior)
               for key in ("blast", "vortex")}
    require(len({row["uuid"] for row in reports.values()}) == 2, "independent cases")
    print(json.dumps(reports, indent=2, allow_nan=False))
