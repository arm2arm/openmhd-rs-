"""Measure amplitude, phase and unresolved potential error in completed F01 outputs."""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from reduce_evolution import SCHEMAS, need, observe


def modes(centroids, volumes, potential, reference, time):
    """Use the two registered Fourier waves of each potential component."""
    translated = centroids - time * np.array([1.0, 0.5, -0.25])
    weights = np.sqrt(volumes)
    predicted = np.empty_like(potential)
    result = []
    max_reference_error = 0.0
    for k, component in enumerate("xyz"):
        b, c = (k + 1) % 3, (k + 2) % 3
        minus = math.tau * (translated[:, b] - translated[:, c])
        plus = math.tau * (translated[:, b] + translated[:, c])
        design = np.column_stack(
            (np.ones(len(centroids)), np.cos(minus), np.sin(minus), np.cos(plus), np.sin(plus))
        )
        expectation = 0.5 * (design[:, 1] - design[:, 3])
        max_reference_error = max(max_reference_error, float(np.max(abs(expectation - reference[:, k]))))
        coeff, _, rank, scale = np.linalg.lstsq(
            weights[:, None] * design, weights * potential[:, k], rcond=None
        )
        need(rank == 5 and np.isfinite(coeff).all() and scale[-1] > 0, "conditioned periodic mode fit")
        predicted[:, k] = design @ coeff
        for j, expected in ((1, 0.5), (3, -0.5)):
            ratio = complex(coeff[j], -coeff[j + 1]) / expected
            wave = [0, 0, 0]
            wave[b], wave[c] = 1, -1 if j == 1 else 1
            result.append(
                dict(
                    component=component,
                    wavevector=wave,
                    amplitude_ratio=abs(ratio),
                    phase_radians=math.atan2(ratio.imag, ratio.real),
                )
            )
    need(max_reference_error <= 3e-14, "independent analytic samples in the saved centroid chart")

    def norm2(field):
        return math.fsum(
            float(w) * math.fsum(float(x) ** 2 for x in row)
            for w, row in zip(volumes, field)
        )

    reference_energy = norm2(reference)
    error_energy = norm2(potential - reference)
    modal_energy = norm2(predicted - reference)
    residual_energy = norm2(potential - predicted)
    closure = abs(error_energy - modal_energy - residual_energy)
    need(reference_energy > 0.0 and closure <= 2e-13 * max(reference_energy, error_energy),
         "weighted orthogonal error decomposition")
    return dict(
        modes=result,
        min_gain=min(r["amplitude_ratio"] for r in result),
        max_gain=max(r["amplitude_ratio"] for r in result),
        max_abs_phase_radians=max(abs(r["phase_radians"]) for r in result),
        relative_potential_l2=math.sqrt(error_energy / reference_energy),
        relative_off_mode_l2=math.sqrt(residual_energy / reference_energy),
        energy_fraction_off_mode=(
            residual_energy / error_energy if error_energy > 1e-24 * reference_energy else None
        ),
        max_reference_difference=max_reference_error,
        normalized_energy_closure=closure / reference_energy,
    )


def analyze(folder, resolution, transport):
    family, reviewed = observe(folder, resolution, transport=transport)
    need(reviewed["complete"] and reviewed["passed"], "a complete F01 crossing with native diagnostics")
    report = json.loads((folder / "result.json").read_bytes())
    receipt = json.loads((folder / "service.json").read_bytes())
    with np.load(folder / "observations.npz", allow_pickle=False) as raw:
        spectral = modes(raw["centroid"], raw["volumes"], raw["potential"], raw["point_reference_a"], report["time"])
    return dict(
        schema="openmhd-f01-fourier-audit-v1",
        selection=dict(n=resolution, motion=family[0][0], mesh=family[0][1], mean=family[0][2], transport=transport),
        uuid=reviewed["uuid"],
        source=family[1],
        protocol=family[2],
        input_artifacts=receipt["outputs"],
        normalized_b_l1=reviewed["relative_l1"],
        dimensional_divergence_rms=reviewed["dimensional_rms"],
        spectral=spectral,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acquired", type=Path)
    parser.add_argument("resolution", type=int, choices=(8, 16, 32))
    parser.add_argument("--transport", choices=tuple(key for key in SCHEMAS if key is not None))
    args = parser.parse_args()
    print(json.dumps(analyze(args.acquired, args.resolution, args.transport), indent=2, sort_keys=True, allow_nan=False))
