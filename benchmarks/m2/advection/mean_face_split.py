"""Attribute the mean-face RMS of saved crossings to their modal and residual potentials."""
import gzip
import json
import math
from pathlib import Path
import tempfile

import numpy as np

from curl_error_split import apply_curl, sha
from divergence_attribution import endpoint_geometry, need
from m2b_o02 import face_divergence, norms
from reduce_evolution import COMPACT_UPWIND_POINT, observe


def reconstruct(raw, measured):
    vol = raw["volumes"]
    potential = raw["potential"]
    chart = raw["centroid"] - np.array([1.0, 0.5, -0.25])
    fitted = np.zeros_like(potential)
    need(len(measured["modes"]) == 6, "all six independent fitted modes")
    for i, component in enumerate("xyz"):
        b, c = (i + 1) % 3, (i + 2) % 3
        for j, sign in enumerate((-1, 1)):
            mode = measured["modes"][2 * i + j]
            wave = [0, 0, 0]
            wave[b], wave[c] = 1, sign
            need(mode["component"] == component and mode["wavevector"] == wave, "registered mode identity")
            theta = math.tau * (chart[:, b] + sign * chart[:, c])
            fitted[:, i] += (-0.5 * sign * mode["amplitude_ratio"]
                            * np.cos(theta + mode["phase_radians"]))
        fitted[:, i] += np.average(potential[:, i] - fitted[:, i], weights=vol)
    residual = potential - fitted
    rms = np.sqrt(np.average(np.sum(residual**2, axis=1), weights=vol)
                  / np.average(np.sum(raw["point_reference_a"]**2, axis=1), weights=vol))
    need(abs(rms - measured["relative_off_mode_l2"]) <= 2e-13, "independently reconstructed Fourier projection")
    return fitted, residual


def split(directory):
    report = json.loads((directory / "result.json").read_bytes())
    selection = report["selection"]
    n = selection["n"]
    _, origin = observe(directory, n, transport=COMPACT_UPWIND_POINT)
    need(origin["complete"] and selection["mesh"] == "fresh-a" and selection["motion"] == "fixed"
         and selection["mean"] == "zero" and n in (8, 16), "registered fixed endpoints")
    pair = json.loads((directory / "paired-review.json").read_bytes())
    measured = pair["candidate"]
    need(measured["uuid"] == origin["uuid"] and measured["relative_l1"] == origin["relative_l1"],
         "independent review of the actual endpoint")
    analytic = json.loads((directory / "exact-curl.json").read_bytes())
    witness = analytic["measurement"]
    reference_archive = (directory / "exact-curl.npz").read_bytes()
    need(sha(reference_archive) == analytic["arrays"]["sha256"] == witness["arrays_sha256"]
         and witness["n"] == n and witness["native"] == pair["baseline"]["uuid"]
         and analytic["workflow"]["terminal"]["status"] == "finished", "retained analytic curl application")
    compressed = (directory / "backend.part000").read_bytes()
    need(selection["binary_parts"] == ["backend.part000"]
         and sha(compressed) == selection["inputs"]["backend.part000"], "original compiled binary part")
    program = gzip.decompress(compressed)
    need(sha(program) == selection["binary_sha256"], "original compiled executable")
    journal = [json.loads(line) for line in (directory / "trajectory.jsonl").read_bytes().splitlines()]
    with np.load(directory / "observations.npz", allow_pickle=False) as raw, \
         np.load(directory / "exact-curl.npz", allow_pickle=False) as exact:
        mesh, cov, shift, geometry = endpoint_geometry(raw["initial_sites"], selection, journal)
        need(np.all(shift == 0.) and np.array_equal(mesh["cell"], raw["centroid"])
             and np.array_equal(mesh["vol"], raw["volumes"])
             and geometry == witness["geometry_input"], "same geometry words in both physical runs")
        fitted, residual = reconstruct(raw, measured["spectral"])
        fields = dict(analytic_cell_average=raw["volume_reference_b"], exact_potential=exact["exact"])
        applications = {}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            exe = path / "f01"
            exe.write_bytes(program)
            exe.chmod(0o700)
            for key, potential in (("actual", raw["potential"]), ("modal", fitted), ("residual", residual)):
                fields[key], applications[key] = apply_curl(path, exe, key, mesh, cov, potential)
        magnitude = max(1., float(np.max(np.abs(fields["actual"]))))
        bound = 256 * np.finfo(float).eps * magnitude * n
        residual_b = float(np.max(abs(fields["actual"] - fields["modal"] - fields["residual"])))
        need(np.array_equal(fields["actual"], raw["magnetic"]) and residual_b <= bound,
             "bitwise native field and linear curl decomposition")
        divergence = {k: face_divergence(mesh, v) for k, v in fields.items()}
        mismatch = float(np.max(abs(divergence["actual"] - raw["dimensional_divergence"][:, 1])))
        linear = float(np.max(abs(divergence["actual"] - divergence["modal"] - divergence["residual"])))
        need(mismatch <= bound and linear <= bound * n, "independent native arithmetic-face diagnostic and superposition")
        stats = {k: norms(v, mesh["vol"]) for k, v in divergence.items()}
        cross = 2. * float(np.average(divergence["modal"] * divergence["residual"], weights=mesh["vol"]))
        need(abs(stats["modal"]["rms"]**2 + stats["residual"]["rms"]**2 + cross - stats["actual"]["rms"]**2)
             <= bound * n, "weighted divergence norm closure")
        out = directory / "mean-face-arrays.npz"
        np.savez_compressed(out, volume=mesh["vol"], **divergence)
    return dict(schema="openmhd-f01-mean-face-split-v1", native=origin["uuid"], n=n,
                source=selection["source"], geometry=geometry, analytic_workflow=analytic["workflow"]["terminal"]["id"],
                applications=applications, norms=stats, weighted_rms_squared_cross=cross,
                curl_superposition_error=residual_b, native_divergence_error=mismatch, divergence_superposition_error=linear,
                arrays_sha256=sha(out.read_bytes()))


if __name__ == "__main__":
    print(json.dumps(split(Path.cwd()), indent=2, sort_keys=True, allow_nan=False))
