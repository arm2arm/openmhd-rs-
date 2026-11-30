"""Audit F01's archived regular-grid divergence without changing the ladder verdict."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from reduce_evolution import SCHEMAS, need, observe
from reduce_fourier_modes import modes


def divergences(field, n):
    grid = field.reshape((n, n, n, 3))
    centered = np.zeros(grid.shape[:-1])
    faces = np.zeros_like(centered)
    for axis in range(3):
        b = grid[..., axis]
        plus, minus = np.roll(b, -1, axis), np.roll(b, 1, axis)
        centered += (n / 2) * (plus - minus)
        normal_face = (b + plus) / 2
        faces += n * (normal_face - np.roll(normal_face, 1, axis))
    return centered.ravel(), faces.ravel()


def rms(values):
    return float(np.sqrt(np.mean(values * values)))


def audit_level(folder, n, transport=None):
    family, row = observe(folder, n, transport=transport)
    motion, mesh, mean = family[0]
    need(mesh == "regular" and motion in ("fixed", "comoving") and row["complete"],
         "completed fixed or rigid comoving Cartesian crossing")
    receipt = json.loads((folder / "service.json").read_bytes())
    shape = (n, n, n)
    grid = (np.indices(shape).reshape(3, -1).T + 0.5) / n
    shift = (1.0, 0.5, -0.25) if motion == "comoving" else (0., 0., 0.)
    with np.load(folder / "observations.npz", allow_pickle=False) as raw:
        centroid, volume = raw["centroid"], raw["volumes"]
        need(np.array_equal(centroid, grid + shift)
             and np.array_equal(raw["initial_sites"], grid)
             and np.array_equal(raw["initial_centroids"], grid)
             and np.all(volume == n ** -3) and np.all(raw["initial_volumes"] == n ** -3),
             "exact cubic chart and cell order")
        field, div = raw["magnetic"], raw["dimensional_divergence"]
        spectral = modes(centroid, volume, raw["potential"], raw["point_reference_a"], 1.)
        centered, faces = divergences(field, n)
        differences = [float(np.max(abs(centered - div[:, 0]))),
                       float(np.max(abs(faces - div[:, 1])))]

    # Earlier cubic static diagnostic budget. It supplies a comparison scale here.
    background = (0.3, -0.2, 0.4) if mean == "imposed" else (0., 0., 0.)
    budget = float(128 * np.finfo(float).eps * ((math.tau + math.hypot(*background)) * n + n * n))
    need(max(differences) <= budget, "independent periodic divergence reproduces both native measurements")

    # An additive compressive mode on a copy of the actual measured field.
    x, y = math.tau * grid[:, 0], math.tau * grid[:, 1]
    injected = field.copy()
    injected[:, 0] += 2. ** -30 * np.sin(x)
    injected_div = divergences(injected, n)
    injected_exact = (2. ** -30 * n * math.sin(math.tau / n)) * np.cos(x)
    need(all(np.max(abs(v - b - injected_exact)) <= budget
             for v, b in zip(injected_div, (centered, faces))),
         "known compressive perturbation response")

    # The continuous curl of sin(2pi x) sin(4pi y) e_z, integrated over cubes.
    # This remains a discrete non-null control even though continuum div curl is zero.
    scale = float(np.sinc(1 / n) * np.sinc(2 / n))
    mixed = scale * math.tau * np.column_stack((2 * np.sin(x) * np.cos(2 * y),
                                               -np.cos(x) * np.sin(2 * y), np.zeros(len(x))))
    mixed_div = divergences(mixed, n)
    coefficient = scale * math.tau * n * (2 * math.sin(math.tau / n) - math.sin(2 * math.tau / n))
    mixed_exact = coefficient * np.cos(x) * np.cos(2 * y)
    need(all(np.max(abs(v - mixed_exact)) <= budget for v in mixed_div),
         "unequal-wave discrete divergence")
    native = row["dimensional_rms"]
    return dict(n=n, uuid=row["uuid"], input_artifacts=receipt["outputs"], previous_case_passed=row["passed"],
                native_rms=native, independent_rms={"cell_ls": rms(centered), "face_mean": rms(faces)},
                independent_max_difference=differences, static_comparison_budget=budget,
                rms_fraction_of_budget={k: native[k] / budget for k in ("cell_ls", "face_mean")},
                perturbed_rms=[rms(v) for v in injected_div], mixed_wave_rms=[rms(v) for v in mixed_div],
                relative_off_mode_potential_l2=spectral["relative_off_mode_l2"],
                magnetic_l1=row["relative_l1"]), family


def audit(directory, transport=None):
    checks = [audit_level(directory / f"n{n}", n, transport=transport) for n in (8, 16, 32)]
    rows, families = zip(*checks)
    family = families[0]
    need(all(f == family for f in families) and len({r["uuid"] for r in rows}) == 3, "one actual ladder")
    trends = {key: all(a["native_rms"][key] > b["native_rms"][key] for a, b in zip(rows, rows[1:]))
              for key in rows[0]["native_rms"]}
    return dict(schema="openmhd-f01-cubic-divergence-audit-v1", family=family[0], transport=transport,
                source=family[1], protocol=family[2], levels=rows, strict_divergence_decrease=trends,
                below_static_comparison_budget=all(v < 1 for r in rows for v in r["rms_fraction_of_budget"].values()),
                controls_detected=all(min(r["perturbed_rms"] + r["mixed_wave_rms"]) > r["static_comparison_budget"]
                                      for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--transport", choices=tuple(key for key in SCHEMAS if key))
    args = parser.parse_args()
    print(json.dumps(audit(args.directory, args.transport), sort_keys=True, indent=2, allow_nan=False))
