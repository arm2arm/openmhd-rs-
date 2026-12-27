"""Reconstruct the C03 Drift display fields from archived endpoints only."""
import argparse
from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
C03 = ROOT / "benchmarks/m2/c03"
OLD = "docs/images/c03_recovery_20261212/drift/planes.npz"
N = 64
ORDER = ("ct128", "fixed", "rigid")

# The recovery reader installs the same C03, Athena and geometry import paths
# as the original display reduction.
sys.path.insert(0, str(C03 / "recovery"))
from reduce import digest, number, read, require
from plot_comparison import DRIFT, grid64
from plot_c03_midplanes import BLAST, TIMES, VORTEX, plane
from review_c03_fields import ct_endpoint, restrict
from voronoi_cartesian_remap import CHANNELS, REST_FRAMES, axis_overlap_table, laboratory_state


def pin(path):
    return {"bytes": path.stat().st_size, "sha256": digest(path)}


def kinetic(snapshot, velocity, time):
    """Project the independently computed lab kinetic energy on this regular product grid."""
    # grid64 has already checked the complete snapshot, identifiers and origin.
    # Require the stronger regular-grid hypothesis for this separable projection.
    native = np.full((N, N, N), np.nan)
    with snapshot.open("rb") as stream:
        for line in stream:
            if not line.startswith(b"CELL "):
                continue
            row = line.split()
            point = tuple(map(number, row[5:8]))
            index = tuple(int(x * N) for x in point)
            volume = number(row[11])
            require(point == tuple((j + .5) / N for j in index)
                    and volume == 1 / N**3 and np.isnan(native[index]), "regular native cell")
            mass, px, py, pz, _ = laboratory_state(tuple(map(number, row[12:17])), velocity)
            native[index] = .5 * math.fsum(p*p for p in (px, py, pz)) / (mass * volume)
    require(np.isfinite(native).all(), "complete source kinetic inventory")

    centers = [Fraction(2*i+1, 2*N) for i in range(N)]
    grid = native
    for axis, speed in enumerate(velocity):
        table = axis_overlap_table(centers, N, Fraction(speed) * Fraction(time))
        # W[target, source] is the intersection length / target width.
        lengths = [[Fraction(0)] * N for _ in centers]
        for j, x in enumerate(centers):
            width, overlaps = table[x]
            require(width == Fraction(1, N), "native axis width")
            for i, overlap in overlaps.items():
                lengths[i][j] = N * overlap
        require(all(sum(row) == 1 for row in lengths), "exact periodic target coverage")
        moved = np.moveaxis(grid, axis, 0)
        grid = np.moveaxis(np.einsum("ij,jkl->ikl", np.asarray(lengths, float), moved), 0, axis)
    return grid


def reference(folder, fixture, registration):
    row = registration[fixture]["spatial"][-1]
    table = folder / "ct" / fixture / "ct-n128.tab.gz"
    record = pin(table)
    require(row["n"] == 128 and record == row["compressed_table"]
            and registration[fixture]["time"] == TIMES[fixture], "registered CT endpoint")
    with gzip.open(table, "rb") as stream:
        native, _ = ct_endpoint(stream, 128, TIMES[fixture], row["cycle"])
    ref = dict(fixture=fixture, table=record, coarse=restrict(native, 16))
    ke = None
    if fixture == BLAST:
        k = .5 * np.sum(native[..., 1:4]**2, axis=-1) / native[..., 0]
        ke = restrict(k[..., None], N)[..., 0]
    return ref, restrict(native, N), ke, dict(table=record, cycle=row["cycle"])


def endpoint(folder, matrix, ref, selection):
    report_path = ROOT / "tests/reference/m2_c03_recovery" / DRIFT / (matrix + ".json.gz")
    report = json.loads(gzip.decompress(report_path.read_bytes()))
    case = report["case"]
    origin = report["measurement"]["origin"]
    require(all(case[k] == v for k, v in selection["build"].items())
            and case["flag"] == selection["flag"] and case["end"] == TIMES[ref["fixture"]]
            and case["motion"] == ("fixed" if matrix.endswith("-fixed") else "rigid-rest"),
            "same Drift binary, motion and end time")
    raw = folder / DRIFT / case["name"]
    inputs = next(p.parent for p in raw.glob("*/inputs/grid.npz")
                  if pin(p) == origin["files"]["grid.npz"])
    snapshot = inputs.parent / "snapshot.txt"
    remap = read(inputs / "remap.json")
    velocity = REST_FRAMES[case["motion"].encode()]
    require(tuple(remap["frame_velocity"]) == velocity and remap["time"] == case["end"],
            "registered laboratory frame")
    # Checks both raw SHA-256 values, linked grid/remap pins, coverage,
    # conservative remap, coarse restriction and the twelve original CT errors.
    grid = grid64(folder, DRIFT, matrix, ref)
    ke = kinetic(snapshot, velocity, case["end"]) if case["fixture"] == BLAST else None
    with np.load(inputs / "grid.npz", allow_pickle=False) as archive:
        coarse_error = float(np.max(np.abs(restrict(grid, 16) - archive["fields"])))
    record = dict(report=pin(report_path), frame_velocity=velocity,
                  coarse_max_abs=coarse_error, registered_errors_reproduced=12,
                  files={"snapshot.txt": {"sha256": remap["snapshot_sha256"], "bytes": snapshot.stat().st_size},
                         "initial.txt": {"sha256": remap["c03_initial_sha256"],
                                         "bytes": (inputs.parent / "initial.txt").stat().st_size},
                         **{name: origin["files"][name] for name in ("grid.npz", "remap.json")}})
    return grid, ke, record


def sample(family, fixture, grid, ke, old, index, record):
    channels = {key: grid[..., i] for i, key in enumerate(CHANNELS)}
    fields = {key: plane(values, fixture) for key, values in channels.items()}
    keys = ("dens", "Bcc1", "press" if fixture == BLAST else "mom1")
    differences = {key: float(np.max(np.abs(fields[key] - old[family + "_" + key][index]))) for key in keys}
    require(all(value == 0 for value in differences.values()), "exact original display planes")
    record["prior_planes_max_abs"] = differences
    out = {key: fields[key] for key in ("dens", "magnetic_energy")}
    if fixture == BLAST:
        out.update(press=fields["press"], kinetic_energy=plane(ke, fixture))
        # Diagnostic only. Neither subtraction nor inversion of projected
        # material averages supplies the kinetic energy in the output.
        residual = channels["Etot"] - channels["magnetic_energy"] - 1.5 * channels["press"] - ke
        record["energy_closure_max_abs_grid64"] = float(np.max(np.abs(residual)))
    require(all(a.shape == (N, N) and np.isfinite(a).all() and np.min(a) >= 0
                for a in out.values()), "complete nonnegative midplanes")
    return out


def statistics(data):
    ct, fixed, rigid = data
    scale = np.sum(np.abs(ct))
    return dict(minimum=data.min(axis=(1, 2)).tolist(), maximum=data.max(axis=(1, 2)).tolist(),
                mean=data.mean(axis=(1, 2)).tolist(), flat_sha256=hashlib.sha256(data.astype("<f8").tobytes()).hexdigest(),
                relative_l1_over_ct={key: float(np.sum(np.abs(delta)) / scale)
                                     for key, delta in (("fixed_ct", fixed-ct), ("rigid_ct", rigid-ct),
                                                        ("rigid_fixed", rigid-fixed))})


def extract(folder, output):
    selection = read(C03 / "recovery/selection-drift.json")
    for name in ("reference_accuracy_v1.json", "voronoi_cartesian_remap.py", "review_c03_fields.py"):
        require(digest(C03 / name) == selection["pins"]["benchmarks/m2/c03/" + name], name)
    registration = read(C03 / "reference_accuracy_v1.json")["fixtures"]
    prior = pin(ROOT / OLD)
    require(prior["sha256"] == read(HERE.parent / "inputs.json")[OLD], "prior archive hash")
    receipt = dict(build=selection["build"], order=ORDER, prior_planes=prior, cases={},
                   python=platform.python_version(), numpy=np.__version__)
    arrays = {}
    with np.load(ROOT / OLD, allow_pickle=False) as old:
        require(old["profile"].item() == "drift", "Drift comparison")
        for family, fixture in (("blast", BLAST), ("vortex", VORTEX)):
            print("Reading", fixture, flush=True)
            entries = receipt["cases"][family] = dict(fixture=fixture, time=TIMES[fixture])
            ref, grid, ke, entries["ct128"] = reference(folder, fixture, registration)
            layers = [sample(family, fixture, grid, ke, old, 0, entries["ct128"])]
            for i, key in enumerate(ORDER[1:], 1):
                grid, ke, entries[key] = endpoint(folder, f"{family}-n64-{key}", ref, selection)
                layers.append(sample(family, fixture, grid, ke, old, i, entries[key]))
            arrays.update({family + "_" + k: np.stack([layer[k] for layer in layers]) for k in layers[0]})
    receipt["fields"] = {key: statistics(data) for key, data in arrays.items()}
    output.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output / "planes.npz", **arrays)
    receipt["planes"] = pin(output / "planes.npz")
    (output / "reduction.json").write_text(json.dumps(receipt, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="directory containing ct/ and bdeda42e1f/")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    extract(args.archive, args.output)
