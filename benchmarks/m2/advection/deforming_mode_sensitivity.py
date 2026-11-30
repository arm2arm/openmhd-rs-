"""Measure amplitude and phase sensitivity on the actual deforming F01 endpoints."""

import gzip
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from curl_error_split import apply_curl, sha
from divergence_attribution import endpoint_geometry, need
from m2b_o02 import face_divergence, norms
from m2c_one_box import FLOW
from mean_face_split import reconstruct
from reduce_evolution import BLENDED_UPWIND_POINT, observe


def audit(directory):
    result = json.loads((directory / "result.json").read_bytes())
    selection = result["selection"]
    n = selection["n"]
    family, row = observe(directory, n, transport=BLENDED_UPWIND_POINT)
    need(family[0] == ("deforming", "fresh-a", "zero") and n in (8, 16) and row["complete"],
         "the registered deforming comparison")
    pair = json.loads((directory / "pair.json").read_bytes())
    case = pair["candidate"]
    need(case["uuid"] == row["uuid"] and case["relative_l1"] == row["relative_l1"],
         "original paired review")
    part, = selection["binary_parts"]
    need(Path(part).name == part, "local binary part")
    binary = (directory / part).read_bytes()
    need(sha(binary) == selection["inputs"][part], "original compressed executable")
    program = gzip.decompress(binary)
    need(sha(program) == selection["binary_sha256"], "original native executable")
    journal = [json.loads(v) for v in (directory / "trajectory.jsonl").read_bytes().splitlines()]

    with np.load(directory / "observations.npz", allow_pickle=False) as raw:
        mesh, cov, shift, geometry = endpoint_geometry(raw["initial_sites"], selection, journal)
        need(np.all(shift == 0.) and np.array_equal(mesh["cell"], raw["centroid"])
             and np.array_equal(mesh["vol"], raw["volumes"]), "actual accepted endpoint geometry")
        spectral = case["spectral"]
        fitted, residual = reconstruct(raw, spectral)
        # Keep the measured residual and the other part of each mode unchanged
        # in each perturbation. The potential's uniform offset has zero curl.
        unit_gain, zero_phase = raw["potential"].copy(), raw["potential"].copy()
        chart = raw["centroid"] - FLOW
        for k in range(3):
            i, j = (k + 1) % 3, (k + 2) % 3
            for index, sign in enumerate((-1, 1)):
                item = spectral["modes"][2 * k + index]
                phase = item["phase_radians"]
                gain = item["amplitude_ratio"]
                theta = math.tau * (chart[:, i] + sign * chart[:, j])
                factor = -0.5 * sign
                shifted = np.cos(theta + phase)
                unit_gain[:, k] += factor * (1. - gain) * shifted
                zero_phase[:, k] += factor * gain * (np.cos(theta) - shifted)
        fields = dict(actual=raw["potential"], fitted_modes=fitted, other_modes=residual,
                      amplitudes_restored=unit_gain, phases_restored=zero_phase, exact=raw["point_reference_a"])
        observations, receipts = {}, {}
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            executable = path / "one-box"
            executable.write_bytes(program)
            executable.chmod(0o700)
            for label, potential in fields.items():
                magnetic, receipts[label] = apply_curl(path, executable, label, mesh, cov, potential)
                if label == "actual":
                    need(np.array_equal(magnetic, raw["magnetic"]), "replayed original evolved curl")
                observations[label] = face_divergence(mesh, magnetic)
        scale = max(1., float(np.max(abs(raw["magnetic"]))))
        bound = 256 * np.finfo(float).eps * scale * n ** 2
        divergence_error = float(np.max(abs(observations["actual"] - raw["dimensional_divergence"][:, 1])))
        sum_error = float(np.max(abs(observations["actual"] - observations["fitted_modes"]
                                     - observations["other_modes"])))
        need(max(divergence_error, sum_error) <= bound, "arithmetic-face diagnostic and mode reconstruction")
        stats = {k: norms(v, mesh["vol"]) for k, v in observations.items()}
        output = directory / "mode-samples.npz"
        np.savez_compressed(output, volume=mesh["vol"], **observations)
    return dict(schema="openmhd-f01-deforming-mode-sensitivity-v1", native=row["uuid"],
                n=n, source=family[1], protocol=family[2], geometry=geometry,
                observations_sha256=result["artifacts"]["observations.npz"],
                binary_sha256=selection["binary_sha256"], mean_face=stats, applications=receipts,
                native_divergence_error=divergence_error, mode_superposition_error=sum_error,
                arrays_sha256=sha(output.read_bytes()))


if __name__ == "__main__":
    print(json.dumps(audit(Path.cwd()), indent=2, sort_keys=True, allow_nan=False))
