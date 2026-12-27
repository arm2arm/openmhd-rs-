#!/usr/bin/env python3
"""Release or audit paired sheet transients at 5, 10 and 20 inverse orbital frequencies."""

import argparse
import cmath
from hashlib import sha256
import importlib.util
import json
import math
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / "sheet-stress"
spec = importlib.util.spec_from_file_location("stress_pilot", PREVIOUS / "check.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)
require, close = pilot.require, pilot.close
STAGES = (5, 10, 20)
N, L, S, G = 32, 8, 1.5, 0.2
H = L / N


def prerequisites():
    directory = PREVIOUS / "rows"
    receipts = json.loads((directory / "provenance.json").read_text())["runs"]
    for name in (*pilot.PILOTS, "oblique_stress_and_mean_q",
                 "nonuniform_time_windows", "laminar_cooling_balance"):
        raw = (directory / f"{name}.txt").read_bytes()
        require(receipts[name]["return_code"] == 0
                and sha256(raw).hexdigest() == receipts[name]["archived_sha256"],
                f"unverified pilot or control {name}")
    pilot.release(directory)
    reference = {}
    for name, gamma in pilot.PILOTS.items():
        pilot.replay(directory, name, gamma)
        lines = (directory / f"{name}.txt").read_text().splitlines()
        reference[name] = [pilot.parse(line, "ROW", pilot.COLUMNS) for line in lines[2:35]]
    return reference


def gravity(density, phase):
    """Direct separable DFT of the density in generator labels, including both conjugates."""
    modes = range(N)
    weight = [[cmath.exp(-1j * math.tau * k * i / N) / N for i in modes] for k in modes]
    radial = [[sum(weight[k][i] * density[j * N + i] for i in modes)
               for j in modes] for k in modes]
    energy, stress = [], []
    for iy in modes:
        if iy == N // 2:
            continue
        my = iy if iy < N // 2 else iy - N
        for ix in modes:
            if ix == iy == 0:
                continue
            amp = sum(weight[iy][j] * radial[ix][j] for j in modes)
            mx = (ix + phase * my + N / 2) % N - N / 2
            kx, ky = math.tau * mx / L, math.tau * my / L
            k = math.hypot(kx, ky)
            power = math.pi * G * abs(amp)**2
            energy.append(-power / k)
            if abs(mx) != N / 2:
                stress.append(power * kx * ky / k**3)
    return math.fsum(energy), math.fsum(stress)


def endpoint(cells, gamma, row):
    """Reconstruct hydro quantities from integrated lab-frame mass, momentum and energy."""
    rho, p, u, v, w = [], [], [], [], []
    for i, cell in enumerate(cells):
        m, px, py, pz, e = cell.values()
        require(m > 0, f"invalid mass in cell {i}")
        x = (i % N + 0.5) * H - L / 2
        rho.append(m / H**2)
        p.append((gamma - 1) * (e - (px**2 + py**2 + pz**2) / (2 * m)) / H**2)
        require(p[-1] > 0, f"invalid pressure in cell {i}")
        u.append(px / m)
        v.append(py / m + S * x)
        w.append(pz / m)

    def mean(values):
        return math.fsum(values) / N**2

    phase = S * row["t"]
    shift = math.floor(phase)
    frac = phase - shift

    def viscous(i):
        y, x = divmod(i, N)

        def difference(field, dx, dy):
            hi = field[((y + dy) % N) * N + (x + dx) % N]
            lo = field[((y - dy) % N) * N + (x - dx) % N]
            return (hi - lo) / (2 * H)

        dxv = (1 - frac) * difference(v, 1, shift) + frac * difference(v, 1, shift + 1)
        return 0.001 * rho[i] * (S - dxv - difference(u, 0, 1))

    potential, grav = gravity(rho, phase)
    indices = range(N**2)
    result = {
        "density": mean(rho), "pressure": mean(p), "rho_min": min(rho), "p_min": min(p),
        "q": mean(math.sqrt(gamma * p[i] / rho[i]) for i in indices) / (math.pi * G * mean(rho)),
        "reynolds": mean(rho[i] * u[i] * v[i] for i in indices),
        "kinetic": mean(rho[i] * (u[i]**2 + v[i]**2 + w[i]**2) / 2 for i in indices),
        "viscous": mean(viscous(i) for i in indices), "gravity": grav, "potential": potential,
    }
    result["alpha"] = (result["reynolds"] + result["viscous"] + grav) / (S * gamma * mean(p))
    for key, value in result.items():
        close(value, row[key], f"endpoint {key}")
    return max(abs(value - row[key]) for key, value in result.items())


def measure(block, gamma, line):
    means = pilot.window(block, gamma, pilot.parse(line, "WINDOW", pilot.MEANS))
    duration = means["end"] - means["start"]
    energy, rates = {}, {}
    for key in ("thermal", "kinetic", "magnetic", "potential"):
        values = [r["pressure"] / (gamma - 1) if key == "thermal" else r[key] for r in block]
        rates[key] = (values[-1] - values[0]) / duration
        energy[key] = (math.fsum(values[1:-1]) + (values[0] + values[-1]) / 2) / (len(values) - 1)
    close(math.fsum(rates.values()), means["storage"], "sum of storage rates")
    means.update(energy_mean=energy, energy_rate=rates,
                 storage_over_cooling=means["storage"] / means["cooling"],
                 residual_over_cooling=means["residual"] / means["cooling"],
                 weighted_over_prediction=means["weighted"] / means["prediction"])
    return means


def replay(path, name, gamma, end, reference, previous):
    raw = path.read_bytes()
    lines = raw.decode("ascii").splitlines()
    stream = iter(lines)

    def take():
        line = next(stream, None)
        require(line is not None, f"truncated output in {path}")
        return line

    header = re.fullmatch(rf"BALANCE_V1 {name} {N} {end} ([0-9a-f]{{64}})", take())
    require(header, f"invalid run header in {path}")
    if previous:
        require(lines[1:1 + len(previous)] == previous, f"changed shorter history in {path}")
    require(take().split() == ["COLUMNS", *pilot.COLUMNS]
            and take().split() == ["MEANS", *pilot.MEANS], f"invalid columns in {path}")
    rows, windows = [], {}

    def record(start):
        window = measure(rows[start:], gamma, take())
        windows[window["start"], window["end"]] = window

    for index in range(16 * end + 1):
        row = pilot.parse(take(), "ROW", pilot.COLUMNS)
        pilot.check_row(row, index, gamma)
        if index < len(reference):
            for key, target in reference[index].items():
                close(row[key], target, f"pilot row {index} {key}")
        if index:
            require(row["cooled"] > rows[-1]["cooled"], "non-increasing cooling")
        else:
            pilot.initial(row, gamma)
        rows.append(row)
        if index and index % 16 == 0:
            record(index - 16)
        if index == 40:
            record(0)
        if index in (32, 80, 160, 320):
            if index > 32:
                record(index // 2)
            record(0)
            require(re.fullmatch(rf"STATE {index // 16} [0-9a-f]{{64}}", take()), "invalid checkpoint")
    require(take() == f"CELLS {N**2}", "missing endpoint cells")
    history = lines[1:lines.index(f"CELLS {N**2}")]
    cells = [pilot.parse(take(), "CELL", ("m", "px", "py", "pz", "e")) for _ in range(N**2)]
    require(take() == f"END {end}" and next(stream, None) is None, "invalid trailer")
    error = endpoint(cells, gamma, rows[-1])

    first, second, whole = windows[0, end / 2], windows[end / 2, end], windows[0, end]
    drift = {key: (second[key] - first[key]) / whole[key] for key in ("q", "pressure")}
    drift["weighted_over_prediction"] = second["weighted_over_prediction"] - first["weighted_over_prediction"]
    drift["stress"] = {key: second[key] - first[key] for key in pilot.STRESSES}
    result = {"sha256": sha256(raw).hexdigest(), "endpoint_max_abs_error": error,
              "half_drift": drift, "windows": list(windows.values())}
    return header[1], history, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("release", "review"))
    parser.add_argument("end", type=int, choices=STAGES)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    reference = prerequisites()
    binary, histories, reports = None, {}, {}
    for end in STAGES:
        if end == args.end and args.phase == "release":
            for name in pilot.PILOTS:
                print(f"--balance {name} {end}")
            return
        for name, gamma in pilot.PILOTS.items():
            case = f"{name}-{end}"
            digest, histories[name], reports[case] = replay(
                args.rows / f"{case}.txt", name, gamma, end, reference[name], histories.get(name))
            require(binary is None or binary == digest, f"executable changed for {case}")
            binary = digest
        if end == args.end:
            break
    print(json.dumps({"executable_sha256": binary, "cases": reports}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
