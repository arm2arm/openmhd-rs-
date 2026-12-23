"""Paired divergence of the compact shared-face curl on one localized field.

usage: localized.py xy|xyz N REFERENCE.npz PROFILES THREADS WORKDIR [PROCESSES]
REFERENCE is the certified average on seed 1. It is computed there first if
the file does not exist. PROFILES is the built `m2c-curl-profiles`. Prints the same rows as `moving-wave-ladder static`.
"""
from pathlib import Path
import subprocess
import sys

import numpy as np

from reference import average

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "reana"))
from m2b_periodic_geometry import irregular_with_ridges  # noqa: E402
from m2c_localized_refinement import B_SCALE, BACKGROUND, field_values  # noqa: E402
from m2c_shared_face_map import Stream  # noqa: E402
from m2c_shared_face_spatial import (  # noqa: E402
    encode_fields, ordered_polygons, polygon_moments, positions)

LENGTH = 1 / B_SCALE
EXPONENTS = {"xy": (1, 1, 0), "xyz": (1, 1, 1)}


def main(name, n, reference, program, threads, folder, processes="1"):
    n, folder = int(n), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    mesh, vertices, groups = irregular_with_ridges(n, positions(n, "seed1"))
    if not Path(reference).exists():
        average(mesh, vertices, groups, EXPONENTS[name], int(processes), reference)
    known = np.load(reference)
    gaps = [float(np.max(np.abs(known["volume"]/mesh["vol"] - 1))),
            float(np.max(np.abs(known["centroids"] - mesh["cell"])))*n]
    if max(gaps) > 1e-10 or np.max(known["uncertainty"])/B_SCALE > 1e-5:
        raise ValueError(f"reference belongs to other cells or is uncertain: {gaps}")
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov

    def measure(tag, values, operator, support):
        source, target = folder / f"{tag}.in", folder / f"{tag}.out"
        source.write_bytes(encode_fields(mesh, values, BACKGROUND, covariance))
        target.unlink(missing_ok=True)
        subprocess.run([program, source, target, threads, operator, support], check=True)
        out = Stream(target)
        labels = [out.label() for _ in range(3)]
        if labels[1] != support or out.count() != n**3:
            raise ValueError("unexpected curl profile")
        rows = out.array(6*n**3).reshape(-1, 6)
        source.unlink()
        return rows[:, :3], rows[:, 3:]

    volume, x = mesh["vol"], mesh["cell"][:, 0]
    exact = known["average"] + BACKGROUND
    field, raw = measure("curl", field_values(mesh, EXPONENTS[name], 2), "shared", "compact-metric")
    _, analytic = measure("exact", exact, "field", "external")
    wave = .25*B_SCALE*np.sin(2*np.pi*x)
    injected = field.copy()
    injected[:, 0] += wave - np.average(wave, weights=volume)
    _, changed = measure("injected", injected, "field", "external")

    def rms(v):
        return float(np.sqrt(np.average(v*v, weights=volume)))

    label = f"localized-{name}-{n}-jitter"
    error = np.average(np.linalg.norm(field - exact, axis=1), weights=volume)
    size = np.average(np.linalg.norm(exact - BACKGROUND, axis=1), weights=volume)
    print(f"FIELD {label} {n**3} {error/B_SCALE:.10e} {error/size:.10e}")
    h, magnitude = np.cbrt(volume), np.linalg.norm(field, axis=1)
    model = .25*B_SCALE*2*np.pi*np.cos(2*np.pi*x)
    for k, operator in enumerate(("cell_ls", "face_mean", "face_limited")):
        pair, response = raw[:, k] - analytic[:, k], changed[:, k] - raw[:, k]
        cross = np.average(response*model, weights=volume)
        numbers = [rms(raw[:, k]), rms(analytic[:, k]), rms(pair), rms(h*pair)/B_SCALE,
                   rms(pair)*LENGTH/B_SCALE, float(np.max(h*np.abs(raw[:, k])/magnitude)),
                   abs(float(volume @ raw[:, k]))/B_SCALE,
                   rms(changed[:, k] - analytic[:, k])*LENGTH/B_SCALE,
                   cross/rms(model)**2, cross/(rms(model)*rms(response))]
        print(f"PAIR {label} {operator} " + " ".join(f"{v:.6e}" for v in numbers))


if __name__ == "__main__":
    main(*sys.argv[1:])
