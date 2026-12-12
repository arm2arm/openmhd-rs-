"""Measure the 32³ blast on the 16³ common grid. This has no acceptance threshold."""
import argparse
import gzip
import json
from pathlib import Path
import tempfile

import numpy as np

from reduce import HERE, build_info, read, require, review
from diagnose_phase2 import blast
from review_c03_campaign import extract_snapshot, sha256_pin
from review_c03_fields import ct_endpoint, difference, restrict
from review_c03_initial import BLAST
from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot


def references(ct_root):
    tables = {}
    registration = read(HERE / "reference_accuracy_v1.json")["fixtures"][BLAST]
    for row in registration["spatial"]:
        n = row["n"]
        path = ct_root / BLAST / f"ct-n{n}.tab.gz"
        require(sha256_pin(path) == row["compressed_table"], "frozen CT table")
        with gzip.open(path, "rb") as stream:
            field, _ = ct_endpoint(stream, n, registration["time"], row["cycle"])
        tables[f"ct{n}"] = restrict(field, 16)
    return tables


def compare(path, build, tables, prereq):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        report = review(path, work, build, prereq)
        case = report["case"]
        require(report["passed"] and case["fixture"] == BLAST and case["n"] == 32, "32³ blast staging")
        extract_snapshot(work / "stitched.txt", work / "snapshot.txt")
        cells, time = unpack_snapshot((work / "snapshot.txt").read_bytes(), 32)
        original, fixture, velocity = c03_origin((work / "initial.txt").read_bytes(), 32)
        require(fixture == BLAST and time == case["end"], "blast initial and endpoint")
        grid, remap = project(cells, original, 32, 16, frame_velocity=velocity, time=time)
        require(remap["exact_source_and_target_volume"] and max(remap["normalized_conserved_error"]) <= 1e-10,
                "conservative mapped volumes")
        np.savez(work / "common.npz", voronoi=grid, **tables)
        trend = blast(work / "common.npz")
        return dict(workflow=report["uuid"], trace=report["commands"][1]["stdout"], trend=trend,
                    differences={k: difference(grid, v) for k, v in tables.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("ct_root", type=Path)
    args = parser.parse_args()
    root = args.campaign
    prereq = None
    if (root / "compatible").exists():
        from prerequisites import verify
        prereq = verify(root)
        require(prereq["passed"], "matched build")
    build = build_info(root / "hl-new") if prereq is None else prereq["build"]
    tables = references(args.ct_root)
    cases = {p.name: compare(p, build, tables, prereq) for p in sorted(root.glob("rec-blast-n32-*"))
             if (p / "state/result.json").is_file()}
    require(cases, "at least one measured endpoint")
    print(json.dumps(dict(build=build, physical_gate_evaluated=False, cases=cases), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
