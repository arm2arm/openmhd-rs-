"""Measure frozen-phase modal tendencies on the registered fixed F01 mesh."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from m2c_one_box import BLENDED_UPWIND_POINT, COMPACT_UPWIND_POINT, LOW_DISSIPATION_POINT, FLOW, Stream, analytical
from m2c_one_box import encode_fields, epoch, positions


PROFILES = (COMPACT_UPWIND_POINT, BLENDED_UPWIND_POINT)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def need(test, why):
    if not test:
        raise ValueError(why)


def coefficients(chart, vol, values):
    """Fit the six potential harmonics and a free constant per component."""
    rows = []
    residual = np.empty_like(values)
    weight = np.sqrt(vol)
    for k in range(3):
        b, c = (k + 1) % 3, (k + 2) % 3
        minus = math.tau * (chart[:, b] - chart[:, c])
        plus = math.tau * (chart[:, b] + chart[:, c])
        terms = np.column_stack(
            (np.ones(len(vol)), np.cos(minus), np.sin(minus), np.cos(plus), np.sin(plus))
        )
        co, _, rank, _ = np.linalg.lstsq(weight[:, None] * terms, weight * values[:, k], rcond=None)
        need(rank == 5 and np.isfinite(co).all(), "finite fitted tendency amplitudes")
        residual[:, k] = values[:, k] - terms @ co
        for j, sign in ((1, -1), (3, 1)):
            response = complex(co[j], -co[j + 1]) / (-0.5 * sign)
            exact = -math.tau * (FLOW[b] + sign * FLOW[c])
            rows.append(dict(component=k, sign=sign, decay=-response.real, frequency=response.imag,
                             exact_frequency=float(exact)))
    return rows, float(np.sqrt(np.average(np.sum(residual**2, axis=1), weights=vol)))


def capture(executable, work, profile, phase, raw, mesh):
    source = work / f"phase-{phase}.bin"
    output = work / f"{profile}-{phase}.bin"
    source.write_bytes(raw)
    proc = subprocess.run([str(executable), str(source), str(output), "2", profile],
                          input=b"rate\n", capture_output=True, timeout=180)
    lines = proc.stdout.decode("ascii").splitlines()
    n = len(mesh["vol"])
    need(proc.returncode == 0 and len(lines) == 2 and lines[0].startswith("ready ")
         and lines[1] == f"rated {n}", "actual native zero-step tendency")
    bound = float(lines[0].split()[1])
    need(math.isfinite(bound) and bound > 0., "positive fixed-geometry bound")
    stream = Stream(output)
    need(stream.label() == "openmhd-f01-point-rate-v1" and stream.count() == n, "native tendency buffer")
    data = stream.array(7 * n).reshape(n, 7)
    need(not stream.reader.read(1) and np.isfinite(data).all()
         and np.array_equal(data[:, :3], mesh["cell"])
         and np.array_equal(data[:, 3], mesh["vol"]), "same signed geometry and finite tendency")
    return data[:, 4:].copy(), dict(input=sha(raw), output=sha(output.read_bytes()), timestep_bound=bound,
                                  stdout=lines, stderr=proc.stderr.decode("utf-8", "replace"))


def measure(config):
    n = config["n"]
    family = config.get("mesh", "fresh-a")
    need(n in (8, 16) and family in ("fresh-a", "regular"), "registered frozen probe")
    profiles = tuple(config.get("profiles", PROFILES))
    need(profiles in (PROFILES, (BLENDED_UPWIND_POINT, LOW_DISSIPATION_POINT)), "registered rate comparison")
    for name, stamp in config["inputs"].items():
        need(sha(Path(name).read_bytes()) == stamp, "same frozen " + name)
    binary = gzip.decompress(Path("backend.part000").read_bytes())
    need(sha(binary) == config["binary"], "immutable native executable")
    points = positions(n, family)
    mesh, moments, velocity, cubic = epoch(points, np.zeros_like(points), "fixed", n, family, 0.)
    need(cubic == (family == "regular"), "registered geometry path")
    results = {profile: [] for profile in profiles}
    snapshots = {}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        executable = work / "compiled"
        executable.write_bytes(binary)
        executable.chmod(0o700)
        for phase in range(8):
            t = phase / 8
            chart = mesh["cell"] - t * FLOW
            potential = analytical(chart)[0]
            data = (b"M2CFADV1" + encode_fields(mesh, potential, np.zeros(3), moments)[8:]
                    + FLOW.astype("<f8").tobytes() * 2 + velocity.astype("<f8").tobytes())
            if phase == 0:
                need(sha(data) == config["original_input"], "recorded initial geometry, field and velocities")
            for profile in profiles:
                tendency, receipt = capture(executable, work, profile, phase, data, mesh)
                rows, remaining = coefficients(chart, mesh["vol"], tendency)
                results[profile].append(dict(time=t, modes=rows, residual_rms=remaining, receipt=receipt))
                snapshots[f"{profile}-{phase}"] = tendency
    measures = {}
    for profile, data in results.items():
        values = [row for field in data for row in field["modes"]]
        measures[profile] = dict(mean_decay=math.fsum(v["decay"] for v in values) / len(values),
                                 decay_range=[min(v["decay"] for v in values), max(v["decay"] for v in values)],
                                 max_abs_frequency_error=max(abs(v["frequency"] - v["exact_frequency"]) for v in values),
                                 maximum_residual_rms=max(r["residual_rms"] for r in data))
    arrays = Path("rates.npz")
    np.savez_compressed(arrays, centroid=mesh["cell"], volume=mesh["vol"], **snapshots)
    return dict(schema="openmhd-f01-frozen-modal-rate-v1", config=config, measures=measures, phases=results,
                arrays_sha256=sha(arrays.read_bytes()))


if __name__ == "__main__":
    selection = json.loads(Path("probe.json").read_bytes())
    print(json.dumps(measure(selection), indent=2, sort_keys=True, allow_nan=False))
