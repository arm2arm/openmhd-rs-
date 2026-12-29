#!/usr/bin/env python3
"""Compare the first updated states with the archived layer runs, without evolving them."""

import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path


BASE = Path(__file__).resolve().parents[4] / "tests/reference/c2_coupled_box"
SOURCES = {"infall": "7718215439", "linear": "a211a392c7", "spatial": "27553dae41"}
CASES = {f"{policy}-{n}-{steps}": (policy, n, steps)
         for policy in ("drift", "linear") for n in (8, 16, 32) for steps in (192, 384)}
EXTRA = {"original_heat_l1", "corrected_heat_l1", "closing_impulse_l1",
         "impulse_change_l1", "impulse_imbalance_l1"}
GAMMA = 5 / 3


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(lines):
    reader = csv.DictReader(lines)
    require(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
            "missing or repeated CSV field")
    data = [{k: float(v) for k, v in row.items()} for row in reader]
    require([r["step"] for r in data] == [0, 1] and
            all(math.isfinite(x) for r in data for x in r.values()), "invalid first update")
    return data


def archived():
    seals = json.loads((BASE / SOURCES["spatial"] / "local.json").read_text())["archives"]
    results = {}
    for study, revision in SOURCES.items():
        raw = (BASE / revision / f"{study}.json.gz").read_bytes()
        require(hashlib.sha256(raw).hexdigest() == seals[study], f"changed archive {study}")
        packet = json.loads(gzip.decompress(raw))
        require(packet["source"].startswith(revision), "wrong reference revision")
        for key, case in packet["cases"].items():
            first, count = key.split("-")
            if study == "spatial":
                name = f"{first}-32-{count}"
            else:
                name = f"{'drift' if study == 'infall' else 'linear'}-{first}-{count}"
            results[name] = rows(case["csv"]["stop"].splitlines()[:3])
    require(results.keys() == CASES.keys(), "incomplete reference matrix")
    return results


def check(path, reference, n, count):
    initial, new = rows(path.read_text().splitlines())
    start, old = reference
    require(new.keys() == old.keys() | EXTRA and all(initial[k] == 0 for k in EXTRA),
            "wrong diagnostic columns")
    require(max(abs(initial[k] - start[k]) for k in start) < 1e-10, "initial state")
    fields = ["a", "tau", "gas_energy", "gas_work", "face_work", "mass_transport",
              "dm_kinetic", "layer_energy"]
    fields += [f"{k}_{i}" for i in range(n) for k in ("rho", "dm_x", "dm_q")]
    require(max(abs(new[k] - old[k]) for k in fields) < 1e-10, "different first transport")
    require(abs(new["a"] - 0.25 * 2.5 ** (1 / count)) < 1e-14 and 0 < new["cfl"] <= 1
            and min(new["min_p"], new["min_rho"]) > 0, "clock, CFL or positivity")
    require(max(abs(new[k]) for k in ("net_force", "momentum", "pair_identity",
                                      "face_error", "kick_residual")) < 1e-10, "balance")
    require(max(abs(new[k] / initial[k] - 1) for k in ("gas_mass", "dm_mass")) < 1e-10,
            "mass balance")

    def total(r):
        return r["gas_energy"] + r["dm_kinetic"] + r["a"] * r["layer_energy"]

    expansion = 0.5 * (new["a"] - initial["a"]) * (new["layer_energy"] + initial["layer_energy"])
    require(max(abs(new["expansion_work"] - expansion),
                abs(total(new) - total(initial) - expansion - new["energy_defect"]),
                abs(new["gas_work"] - new["face_work"]),
                abs(new["gas_energy"] - initial["gas_energy"] - new["gas_work"])) < 1e-11,
            "energy or work accounting")
    require(all(new[k] >= 0 for k in EXTRA)
            and min(new[k] for k in ("closing_impulse_l1", "impulse_change_l1", "original_heat_l1")) > 0
            and max(new["corrected_heat_l1"], new["impulse_imbalance_l1"]) < 1e-14,
            "paired impulse residual")

    # The unmodified state is the counterfactual closing kick, with the
    # very same transport. Reconstruct the changed impulse plane by plane.
    change, kinetic, heat, floor, entropy = [], [], [], [], []
    k0 = min(initial[f"entropy_{i}"] for i in range(n))
    for i in range(n):
        rho, q, p, k = (new[f"{field}_{i}"] for field in ("rho", "q", "pressure", "entropy"))
        require(min(rho, p, k) > 0 and abs(k / (p / rho ** GAMMA) - 1) < 1e-10, "plane state")
        previous = old[f"q_{i}"]
        change.append(rho * (q - previous) / n)
        kinetic.append(0.5 * change[-1] * (q + previous))
        require(abs(kinetic[-1] + (p - old[f"pressure_{i}"]) / (n * (GAMMA - 1))) < 1e-14,
                "energy transfer within plane")
        heat.append(p)
        floor.append(k0 * rho ** GAMMA)
        entropy.append(k / initial[f"entropy_{i}"])
    require(max(abs(change[i] + change[-1 - i]) for i in range(n // 2)) < 1e-14
            and abs(math.fsum(map(abs, change)) - new["impulse_change_l1"]) < 1e-14
            and abs(math.fsum(map(abs, kinetic)) - new["original_heat_l1"]) < 1e-14,
            "independent impulse or heat reconstruction")

    thermal = math.fsum(heat) / math.fsum(floor)
    central = 0.5 * (entropy[n // 2 - 1] + entropy[n // 2])
    return dict(minimum_k=min(entropy), central_k=central, thermal_ratio=thermal,
                min_pressure=new["min_p"], impulse_fraction=new["impulse_change_l1"] / new["closing_impulse_l1"],
                original_heat_l1=new["original_heat_l1"], corrected_heat_l1=new["corrected_heat_l1"],
                physical_pass=min(min(entropy), thermal) >= 1 - 1e-10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--case", choices=CASES, help="check one workflow in isolation")
    options = parser.parse_args()
    base = archived()
    results = {}
    for name in ([options.case] if options.case else CASES):
        _, n, count = CASES[name]
        results[name] = check(options.directory / f"{name}.csv", base[name], n, count)
    print(json.dumps(results, indent=2, allow_nan=False))
    return int(not all(item["physical_pass"] for item in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
