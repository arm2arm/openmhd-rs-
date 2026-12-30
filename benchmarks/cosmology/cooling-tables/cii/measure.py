"""Independent two-population calculation and thermal histories. REANA only."""

from decimal import Decimal as D, getcontext
from itertools import product
import json
from math import log2
from pathlib import Path
import re
import sys

# Stage the original table receipt reader next to this file.
from reduce import digest, measure, records, require


# At the lowest density the radiative transitions nearly cancel. Retain
# guard digits beyond the 60-digit collisional versus radiative check.
getcontext().prec = 90
KB = D("1.380649e-23")
MP = D("1.67262192595e-27")
PI = D("3.1415926535897932384626433832795028841971693993751058209749445923078164")
C = D("299792458")
RADIATION = 8 * PI**5 * KB**4 / (15 * (D("6.62607015e-34") * C)**3)
THOMSON = D("6.6524587051e-29")
M_ELECTRON = D("9.1093837139e-31")
GAP = D("91.25")
A = D("2.3e-6")
FIELDS = ("u", "electrons", "line", "compton", "net", "seconds")
LIMIT = D("1e-11")
COUNTS = dict(controls=19, paths=14)


def population(rho, z, metal):
    """Neutral H/He, carbon ion density, fixed kinetic heat capacity and CMB."""
    hi = D("0.76") * (1 - metal) * rho / MP
    he = D("0.24") * (1 - metal) * rho / (4 * MP)
    ions = rho * metal / (12 * MP)
    cv = D("1.5") * KB * (hi + he + 2 * ions) / rho
    bath = D("2.72548") * (1 + z)
    occupation = 1 / ((GAP / bath).exp() - 1)
    upward = 2 * A * occupation
    downward = A * (1 + occupation)
    coefficient = 4 * THOMSON * RADIATION * bath**4 * KB / (M_ELECTRON * C)

    def evaluate(t):
        # Published fits use cm^3/s. Compute transitions per m^3 per second.
        h = D("7.6e-10") * (t / 100) ** D("0.14")
        e = D("8.7e-8") * (t / 2000) ** D("-0.37")
        down = (hi * h + ions * e) / D("1e6")
        up = 2 * down * (-GAP / t).exp()
        ratio = (upward + up) / (downward + down)
        lower = ions / (1 + ratio)
        upper = lower * ratio
        line = GAP * KB * (lower * up - upper * down)
        photons = GAP * KB * (upper * downward - lower * upward)
        require(abs(line / photons - 1) < D("1e-60"), "population balance")
        compton = coefficient * ions * (t - bath)
        net = line + compton
        return cv * t, ions, line, compton, net, abs(rho * cv * t / net)

    return cv, evaluate


def reference_path(label, n):
    """Integrate dT/dt at fixed volume with no interpolation or trial solves."""
    t, z = {"cool": (D(400), D(3)), "heat": (D(110), D(60))}[label]
    rho, metal = D("2e-23"), D("0.002")
    require(n in (256, 512), "reference resolution")
    cv, evaluate = population(rho, z, metal)
    u, _, _, _, _, seconds = evaluate(t)
    duration = seconds / 10

    def slope(temp):
        return -evaluate(temp)[4] / (rho * cv)

    def endpoint(n):
        temp = t
        h = duration / n
        for _ in range(n):
            k1 = slope(temp)
            k2 = slope(temp + h * k1 / 2)
            k3 = slope(temp + h * k2 / 2)
            k4 = slope(temp + h * k3)
            temp += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        return temp * cv

    final = endpoint(n)
    return dict(case=label, steps=n, u=str(u), duration=str(duration),
                energy=str(final), kelvin=str(final / cv))


def snapshots(rows, nodes):
    if nodes:
        inputs = product(["1e-26", "1e-16"], ["100", "500", "2000"], ["0", "63"], ["0.003"])
        tolerance = LIMIT
    else:
        inputs = product(["1e-23", "1e-19", "4e-18"], ["106", "177", "470", "1800"],
                         ["3.25", "44.5"], ["0.0005", "0.0025"])
        tolerance = D("0.003")
    remaining = {tuple(map(D, entry)) for entry in inputs}
    worst = {key: 0. for key in FIELDS}
    worst["inverse"] = 0.
    for row in rows:
        rho, t, z, metal, *values, inverse = map(D, row)
        remaining.remove((rho, t, z, metal))
        require(len(values) == 6 and 0 <= inverse <= D("2e-12"), "round trip")
        worst["inverse"] = max(worst["inverse"], float(inverse))
        _, evaluate = population(rho, z, metal)
        for key, actual, expected in zip(FIELDS, values, evaluate(t)):
            diff = abs(actual / expected - 1)
            require(diff <= tolerance, key + " at " + str(row[:4]))
            worst[key] = max(worst[key], float(diff))
    require(not remaining, "state inventory")
    return dict(states=len(rows), worst_relative=worst)


def histories(data, references, label, t, z):
    inputs = (D("2e-23"), D(t), D(z), D("0.002"))
    coarse, fine = (references[f"{label}-{n}"] for n in (256, 512))
    require((coarse["u"], coarse["duration"]) == (fine["u"], fine["duration"]), "initial data")
    u, duration, exact, final_t = (D(fine[k]) for k in ("u", "duration", "energy", "kelvin"))
    reference_change = abs(D(coarse["energy"]) / exact - 1)
    require(reference_change <= LIMIT, "RK4 reference")
    levels = []
    for n in (8, 16, 32):
        row, = data(f"zone_carbon_{label}_{n}", "HISTORY")
        rho, t0, epoch, metal, steps, dt, start, end, balance, cooled, heated = map(D, row)
        require((rho, t0, epoch, metal) == inputs and steps == n, "trajectory inputs")
        require(abs(start / u - 1) <= LIMIT and abs(dt / duration - 1) <= LIMIT, "initial time")
        require(0 <= balance <= D("1e-10") and
                abs((end + cooled - heated) / start - 1) <= D("1e-10"), "thermal ledger")
        require((heated == 0 < cooled and end < start) if label == "cool" else
                (cooled == 0 < heated and end > start), "thermal direction")
        error = float(abs(end / exact - 1))
        step = dict(steps=n, u=float(end), error=error, balance=float(balance),
                    cooled_per_kg=float(cooled), heated_per_kg=float(heated))
        if levels:
            order = log2(levels[-1]["error"] / error)
            require(order >= 0.9, "first order")
            step["order"] = order
        levels.append(step)
    require(levels[-1]["error"] <= 1e-3, "finest error")
    return dict(start_temperature=t, redshift=z, start_u=float(u), duration=float(duration),
                rk4_u=float(exact), rk4_temperature=float(final_t),
                rk4_relative_change=float(reference_change), levels=levels)


def read_references(path, runs):
    results = {}
    controls_end = max(job["end"] for job in runs["tests"]
                       if not job["test"].split("::")[-1].startswith("zone_"))
    prefix = "om26-ct547-" + runs["build"]["plan"][:10] + "-rk4-"
    for job in json.loads(Path(path).read_bytes()):
        record = json.loads(job["progress"])
        key = f'{record["case"]}-{record["steps"]}'
        require(key not in results and job["workflow"] == prefix + key + ".1", "reference name")
        require(job["status"] == "finished" and job["start"] >= controls_end, "reference ordering")
        require(f'python3 -B measure.py rk4 {record["case"]} {record["steps"]} >' in job["command"],
                "reference invocation")
        lines = job["receipt"].splitlines()
        require(lines[:2] == [digest(Path(name).read_bytes()) + "  " + name
                              for name in ("measure.py", "reduce.py")], "reference code")
        require(lines[2] == digest(job["command"].encode()) + "  execute.sh", "reference script")
        require(lines[4:] == [str(2 << 30), "status 0",
                              digest(job["progress"].encode()) + "  progress"], "reference proof")
        results[key] = record
    require(len(results) == 4, "reference inventory")
    return results


def compare(path, references_path):
    # Re-run all original numerical limits and check the same three tables.
    original = measure(path, **COUNTS)
    require(original["identities"] == {
        "analytic": "e51da21fa75d0433496f698e0b3cad20a3b0cdda167839744eb9bcd25ac6ac26",
        "hot": "13de68d20b4cf80a5c8ebfed416c0256c6a867347d678ac06d1f87538bd48904",
        "synthetic_uv": "7d540c98e1b432e3947c066a6946274a69a935ad2abfe0daf2b2eceefd94d2d2"
    }, "historical table identities")
    raw, result = records(path, **COUNTS)

    def rows(name, key):
        return [r[1:] for r in raw[name] if r and r[0] == key]

    def identity(names):
        digests = []
        for name in names:
            row, = rows(name, "TABLE")
            key, = row
            require(bool(re.fullmatch("[0-9a-f]{64}", key)), "digest")
            digests.append(key)
        require(len(set(digests)) == 1, "same table")
        return digests[0]

    names = ["carbon_" + k for k in ("nodes", "domain", "equilibrium", "primordial")]
    paths = [f"zone_carbon_{label}_{n}" for label in ("cool", "heat") for n in (8, 16, 32)]
    result["identities"] = dict(small=identity(names), interior=identity(["carbon_interior"]),
                               histories=identity(paths))
    require(len(set(result["identities"].values())) == 3, "different grids")
    result["legacy_identities"] = original["identities"]
    result["precision"] = getcontext().prec
    result["nodes"] = snapshots(rows("carbon_nodes", "STATE"), True)
    result["interior"] = snapshots(rows("carbon_interior", "STATE"), False)
    signs = [list(map(float, r)) for r in rows("carbon_equilibrium", "BALANCE")]
    require([r[0] for r in signs] == [-1., -1e-9, 0., 1e-9, 1.], "offsets")
    for offset, t, line, cmb, net, inverse in signs:
        require(t == 2.72548 * 52.5 + offset, "CMB temperature")
        if offset == 0:
            require(line == cmb == 0., "radiative equilibrium")
        else:
            require(all(v * offset > 0 for v in (line, cmb, net, inverse)), "thermal signs")
    result["offset_temperature_line_compton_net_inverse_net"] = signs
    references = read_references(references_path, json.loads(Path(path).read_bytes()))
    result["references"] = digest(Path(references_path).read_bytes())
    result["cool"] = histories(rows, references, "cool", 400, 3)
    result["heat"] = histories(rows, references, "heat", 110, 60)
    return result


if __name__ == "__main__":
    if sys.argv[1] == "rk4":
        result = reference_path(sys.argv[2], int(sys.argv[3]))
    else:
        result = compare(sys.argv[1], sys.argv[2])
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
