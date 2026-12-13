"""Reproduce the 12 December C03 midplanes from archived and local reductions.

The extract step needs the C03 review environment. The plot step needs only
NumPy and Matplotlib. The 64³ planes are illustrative. No gate is evaluated.
"""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np


RESOLVED = "ae975aa17c"
GUIDE = "f9395b2ddf"
DRIFT = "bdeda42e1f"
COMPARISONS = {
    "vortex": ((RESOLVED, "vortex-n64-fixed"), (RESOLVED, "vortex-n64-rigid")),
    "blast": ((RESOLVED, "blast-n64-rigid"), (GUIDE, "blast-n64-rigid")),
}


def grid64(folder, revision, matrix, reference):
    from reduce import ROOT, digest, read, require
    from review_c03_campaign import sha256_pin
    from review_c03_fields import difference, restrict
    from voronoi_cartesian_remap import c03_origin, project, unpack_snapshot

    path = ROOT / "tests/reference/m2_c03_recovery" / revision / (matrix + ".json.gz")
    report = json.loads(gzip.decompress(path.read_bytes()))
    case = report["case"]
    require(case["source"].startswith(revision) and case["matrix"] == matrix and case["n"] == 64,
            "64³ recovery case")
    origin = report["measurement"]["origin"]
    require(reference["fixture"] == case["fixture"] == origin["fixture"]
            and reference["table"] == origin["files"]["ct-n128.tab.gz"], "same CT input")
    raw = folder / revision / case["name"]
    inputs = next(p.parent for p in raw.glob("*/inputs/grid.npz")
                  if sha256_pin(p) == origin["files"]["grid.npz"])
    require(sha256_pin(inputs / "remap.json") == origin["files"]["remap.json"], "archived remap")
    remap = read(inputs / "remap.json")
    snapshot, initial = (inputs.parent / name for name in ("snapshot.txt", "initial.txt"))
    require(digest(snapshot) == remap["snapshot_sha256"]
            and digest(initial) == remap["c03_initial_sha256"], "snapshot and initial state")
    cells, end = unpack_snapshot(snapshot.read_bytes(), 64)
    original, fixture, velocity = c03_origin(initial.read_bytes(), 64)
    require(fixture == case["fixture"] and end == case["end"] == origin["time"], "fixture and time")
    grid, checks = project(cells, original, 64, 64, frame_velocity=velocity, time=end)
    require(checks["exact_source_and_target_volume"] and max(checks["normalized_conserved_error"]) <= 1e-10,
            "laboratory-frame conservative remap")
    with np.load(inputs / "grid.npz", allow_pickle=False) as archive:
        coarse = archive["fields"]
    require(np.max(np.abs(restrict(grid, 16) - coarse)) <= 2e-12, "consistent coarse cell averages")
    errors = difference(coarse, reference["coarse"])
    require(len(errors) == 12 and errors == report["measurement"]["reference_accuracy"]["fields"]["errors"],
            "reproduced twelve registered field errors")
    print(revision, matrix, "archived L1 errors reproduced", flush=True)
    return grid


def extract(folder, output, drift=False):
    from reduce import HERE, read, require
    from plot_c03_midplanes import BLAST, VORTEX, plane
    from review_c03_campaign import sha256_pin
    from review_c03_fields import ct_endpoint, restrict
    from voronoi_cartesian_remap import CHANNELS

    registration = read(HERE / "reference_accuracy_v1.json")["fixtures"]
    planes = {"profile": "drift" if drift else "historical"}
    for family, fixture in (("vortex", VORTEX), ("blast", BLAST)):
        row = registration[fixture]["spatial"][-1]
        table = folder / "ct" / fixture / "ct-n128.tab.gz"
        pin = sha256_pin(table)
        require(row["n"] == 128 and pin == row["compressed_table"], "frozen CT128 endpoint")
        with gzip.open(table, "rb") as stream:
            values, _ = ct_endpoint(stream, 128, registration[fixture]["time"], row["cycle"])
        reference = dict(fixture=fixture, table=pin, coarse=restrict(values, 16))
        grids = [restrict(values, 64)]
        del values
        cases = ([(DRIFT, f"{family}-n64-{m}") for m in ("fixed", "rigid")]
                 if drift else COMPARISONS[family])
        for revision, matrix in cases:
            grids.append(grid64(folder, revision, matrix, reference))
        for key in ("dens", "Bcc1", "press" if family == "blast" else "mom1"):
            planes[family + "_" + key] = np.stack([plane(g[..., CHANNELS.index(key)], fixture) for g in grids])
    np.savez_compressed(output, **planes)


def plot(path, directory):
    import matplotlib.pyplot as plt

    settings = {
        "vortex": ("Orszag–Tang vortex at t = 1", "x–y plane at z = 0.5", "Fixed", "Rigid",
                   "Resolved profile on both grids",
                   [("dens", "Density", "viridis", .04, .44, .10),
                    ("mom1", "x momentum", "RdBu_r", -.28, .28, .18),
                    ("Bcc1", "Magnetic field Bₓ", "RdBu_r", -.60, .60, .60)]),
        "blast": ("Magnetized blast at t = 0.02", "x–z plane at y = 0.5", "Resolved", "Guide",
                  "Rigid-rest runs for both profiles",
                  [("dens", "Density", "viridis", .2, 2.4, .6),
                   ("press", "Gas pressure", "inferno", 0., 36., 12.),
                   ("Bcc1", "Magnetic field Bₓ", "viridis", 4.8, 8.4, 1.)]),
    }
    directory.mkdir(parents=True, exist_ok=True)
    ink, muted = "#102740", "#465D71"
    plt.rcParams.update({"text.color": ink, "xtick.color": muted, "ytick.color": muted,
                         "font.family": "DejaVu Sans", "font.size": 11})
    with np.load(path, allow_pickle=False) as archive:
        for name, (title, cut, first, second, scope, rows) in settings.items():
            if "profile" in archive and archive["profile"].item() == "drift":
                first, second, scope = "Fixed", "Rigid", "Drift on both grids"
            fig = plt.figure(figsize=(14, 9.65), facecolor="white")
            fig.text(.028, .948, title, weight="bold", size=21)
            fig.text(.028, .905, f"{scope}   •   {cut}   •   Laboratory frame   •   Periodic unit box   •   Code units",
                     color=muted, size=12)
            positions = [.079, .246, .413, .63, .797]
            headers = ["CT 128³ → 64³", first + " 64³", second + " 64³", first + " − CT", second + " − CT"]
            for x, label in zip(positions, headers):
                fig.text(x + .079, .85, label, weight="bold", ha="center", size=12)
            for j, (key, label, palette, low, high, limit) in enumerate(rows):
                y = .61 - .266 * j
                fig.text(.021, y + .114, label, weight="bold", va="center", rotation=90, ha="center", size=13)
                ref, a, b = archive[name + "_" + key]
                for i, data in enumerate((ref, a, b, a - ref, b - ref)):
                    x = positions[i]
                    lo, hi, cmap = (low, high, palette) if i < 3 else (-limit, limit, "RdBu_r")
                    if data.shape != (64, 64) or not (lo <= data.min() <= data.max() <= hi):
                        raise ValueError(f"{name} {key} has a missing or clipped value")
                    ax = fig.add_axes([x, y, .156, .226])
                    image = ax.imshow(data, interpolation="none", origin="lower", extent=(0, 1, 0, 1),
                                      cmap=cmap, vmin=lo, vmax=hi)
                    ax.set_frame_on(False)
                    ax.set_xticks([0., .5, 1.] if j == 2 and i in (0, 3) else [])
                    ax.set_yticks([0., .5, 1.] if i == 0 else [])
                    ax.tick_params(length=0, pad=3, labelsize=9)
                    if i in (2, 4):
                        bar = fig.colorbar(image, cax=fig.add_axes([x + .162, y, .007, .226]),
                                           ticks=np.linspace(lo, hi, 5))
                        bar.ax.tick_params(length=0, pad=2, labelsize=9)
                        bar.outline.set_visible(False)
            fig.text(.028, .012, "The two central layers are averaged. Signed errors use the 64³ display grid. "
                     "The acceptance tests compare fields on the 16³ grid.", color=muted, fontsize=11)
            fig.savefig(directory / (name + ".png"), dpi=160)
            plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("extract", "plot"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--drift", action="store_true", help="extract fixed and rigid fields from the final Drift campaign")
    args = parser.parse_args()
    if args.mode == "extract":
        extract(args.source, args.output, args.drift)
    elif args.drift:
        parser.error("plot reads the profile from the archive, use --drift with extract")
    else:
        plot(args.source, args.output)
