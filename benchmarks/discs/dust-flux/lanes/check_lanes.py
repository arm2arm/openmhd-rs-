"""Replay signed lane captures and compare with the interior trace solution."""

import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile

# REANA stages the files flat. In the repository reuse the parent unchanged.
if not Path(__file__).with_name("reduce_flux.py").exists():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reduce_flux import N, Z, profiles, read_frame


CASES = {"reversal": (0.0045, 0.2), "positive": (-0.0045, 0.2), "null": (0., 0.)}
EPS, B, W, TAU = 1e-7, 0.2, -0.04, 0.25
VOLUME = 6 * (24 / 61)**2
CENTRES = [i for i, z in enumerate(Z) if abs(z) <= 1]
SCALES = (1, 1, EPS, 1, EPS)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def solution(name, t):
    delta, u = CASES[name]
    decay = math.exp(-t / TAU)
    travel = -TAU * math.expm1(-t / TAU)
    return dict(w=W * decay, K=EPS * B, C=EPS * u * decay * (delta - B * u * travel),
                Dz=u * decay * (u * travel - delta / B))


def pooled(samples):
    """Samples are (time weight times represented volume, within-bin values)."""
    total = math.fsum(a for a, _ in samples)
    means = {}
    for key in ("C", "K", "w", "Dz"):
        if any(s[key] is None for _, s in samples):
            means[key] = None
        else:
            means[key] = math.fsum(a * s[key] for a, s in samples) / total
    means["minus_mean_C_over_mean_K"] = -means["C"] / means["K"] if means["K"] else None
    return means


def native(stream, name, n, j):
    delta, u = CASES[name]
    bins = [[0.] * 5 for _ in Z]
    count = (4 * (n // N))**2 // 2
    v0 = VOLUME / (2 * n)
    for plane in range(n):
        z = 6 * (plane + 0.5) / n - 3
        for sign in (-1, 1):
            row = stream.readline().split()
            require(len(row) == 9 and row[:4] == ["LANE", str(plane), str(sign), str(count)],
                    "native plane inventory")
            values = tuple(map(float, row[4:]))
            require(all(map(math.isfinite, values)) and min(values[:3]) > 0
                    and abs(values[0] / v0 - 1) <= 1e-10, "native lane state")
            if j == 0:
                w, r = W + sign * u, EPS * (1 + B * z + sign * delta)
                target = (1., 1., r, w, r * w)
                require(all(abs(a / v0 - b) <= 1e-10 * scale
                            for a, b, scale in zip(values, target, SCALES)), "initial condition")
            slot = bins[plane // (n // N)]
            for k, value in enumerate(values):
                slot[k] += value
    return bins


def frame(stream, folder, name, n, j, last, retries):
    row = stream.readline().split()
    require(len(row) == 6 and row[:2] == ["FRAME", str(j)], "frame inventory")
    t, steps, repeated, dt = float(row[2]), int(row[3]), int(row[4]), float(row[5])
    require(t == 0.1 * j and (steps == repeated == dt == 0 if not j else
            steps > last and repeated >= retries and 0 < dt <= 0.055000000001
            and (steps - last) * dt >= 0.1 - 1e-12), "step history")
    native_bins = native(stream, name, n, j)
    table = "".join(stream.readline() for _ in range(N + 1))
    (folder / f"dust-{j:08d}.tsv").write_bytes(table.encode("ascii"))
    bins = read_frame(folder, j)
    residual = max(abs(a - b) / (VOLUME / N * s) for left, right in zip(native_bins, bins)
                   for a, b, s in zip(left, right, SCALES))
    require(residual <= 1e-10 and all(min(row[:3]) > 0 for row in bins), "observer mismatch")
    v, gas, dust, vw, dw = map(math.fsum, zip(*bins))
    meta = dict(t=t, steps=steps, repeated=repeated, max_dt=dt, observer_error=residual,
                volume=v, gas_mass=gas, dust_mass=dust, volume_w=vw, dust_w=dw)
    return meta, bins


def analyze(packet, name, n, binary):
    require(n in (61, 122) and name in CASES, "unknown case")
    stream = io.StringIO(packet)
    require(stream.readline().split() == ["LANES_V1", name, str(n), binary], "run identity")
    steps = repeats = 0
    frames, measured, predicted, dynamic = [], [], [], []
    max_k = max_w = max_d = max_mass = 0.
    missing, wrong_sign = 0, 0
    with tempfile.TemporaryDirectory() as directory:
        for j in range(5):
            item, bins = frame(stream, Path(directory), name, n, j, steps, repeats)
            steps, repeats = item["steps"], item["repeated"]
            max_mass = max(max_mass, abs(item["volume"] / VOLUME - 1),
                           abs(item["gas_mass"] / VOLUME - 1),
                           abs(item["dust_mass"] / (EPS * VOLUME) - 1))
            p = profiles(bins)
            ref = solution(name, item["t"])
            sample = []
            for i in CENTRES:
                v, _, _, vw, _ = bins[i]
                obs = dict(w=vw / v, C=p["C"][i], K=p["K"][i], Dz=p["Dz"][i])
                require(all(x is None or math.isfinite(x) for x in obs.values()), "invalid quotient")
                weight = v * (0.5 if j in (0, 4) else 1)
                sample.append((weight, obs))
                predicted.append((weight, ref))
                max_k = max(max_k, abs(obs["K"] / ref["K"] - 1))
                max_w = max(max_w, abs(obs["w"] - ref["w"]))
                d = obs["Dz"]
                if d is None:
                    missing += 1
                else:
                    err = abs(d - ref["Dz"])
                    max_d = max(max_d, err)
                    wrong_sign += int(name != "null" and d * ref["Dz"] <= 0)
                    if j:
                        dynamic.append(err)
            measured.extend(sample)
            frames.append(dict(**item, measured=pooled(sample), reference=ref))
    require(stream.read().splitlines() == ["COMPLETE 4"], "truncated or extra packet data")
    scale = N / n
    rms = math.hypot(*dynamic) / math.sqrt(len(dynamic)) if len(dynamic) == 84 else None
    checks = dict(totals=max_mass <= 1e-10, gradient=max_k <= 0.005 * scale,
                  mean_velocity=max_w <= 5e-4 * scale, supported=not missing,
                  sign=not wrong_sign, coefficient=not missing and
                  (max_d < 1e-7 if name == "null" else max_d <= 1e-4 * scale))
    return dict(passed=all(checks.values()), checks=checks, frames=frames,
                measured=pooled(measured), reference=pooled(predicted),
                peak_total_fractional_error=max_mass, peak_relative_K_error=max_k,
                peak_speed_error=max_w, peak_Dz_error=None if missing else max_d,
                dynamic_Dz_rms=rms, missing=missing, wrong_sign=wrong_sign)


def review(logs):
    meta = json.loads((logs / "provenance.json").read_bytes())
    binary = meta["binaries"]["disc-lanes"]
    require(len(binary) == 64 and all(c in "0123456789abcdef" for c in binary), "bad digest")
    cases, convergence = {}, {}
    for name in CASES:
        for n in (61, 122):
            key = f"{name}-{n}"
            receipt = meta["runs"][key]
            raw = (logs / f"{key}.txt").read_bytes()
            lf = receipt["trailing_lfs_removed"]
            require(receipt["inputs"] == {"solver": binary}
                    and receipt["args"] == ["timeout", "900", "./solver", name, str(n)]
                    and receipt["return_code"] == 0 and receipt["memory"] == "4Gi"
                    and receipt["threads"] == receipt["cpu"] == 1
                    and receipt["archived_sha256"] == hashlib.sha256(raw).hexdigest()
                    and lf in (0, 1)
                    and receipt["output_sha256"] == hashlib.sha256(raw + b"\n" * lf).hexdigest(),
                    f"{key}: receipt")
            cases[key] = analyze(raw.decode("ascii"), name, n, binary)
        if name != "null":
            coarse, fine = (cases[f"{name}-{n}"]["dynamic_Dz_rms"] for n in (61, 122))
            convergence[name] = None not in (coarse, fine) and fine < coarse
    passed = all(d["passed"] for d in cases.values()) and all(convergence.values())
    return dict(passed=passed, binary=binary, rms_decreases=convergence, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    result = review(parser.parse_args().logs)
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(0 if result["passed"] else 1)
