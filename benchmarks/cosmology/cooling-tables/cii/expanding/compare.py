"""Verify the registered controls and matched histories on a REANA worker."""
import json
from math import isfinite, log2
from pathlib import Path
import re
import sys

from measure import A, C, D, GAP, KB, MP, PI, digest, require
from reference import LENGTH, RHO, RHO0, WIDTH, Z


def inspect(runs, prior):
    build = runs["build"]
    require(build["status"] == "finished" and build["threads"] <= 4, "build")
    require(build["memory.max"] == str(16 << 30), "build allocation")
    require(all(row["status"] == 0 for row in build["commands"]), "preflight")
    commands = [row["argv"] for row in build["commands"]]
    require(commands[0] == ["cargo", "fmt", "--all", "--", "--check"], "format")
    require(commands[1][1] == "clippy" and commands[1][-2:] == ["-D", "warnings"], "lint")
    require(commands[2][1] == "test" and "--no-run" in commands[2], "compile")
    programs = build["programs"]
    expected = {(k, test) for k, v in programs.items() for test in v["tests"]}
    expected |= {("reference", f"{label}-{n}") for label in ("cool", "heat") for n in (128, 256)}
    require(len(expected) == 27, "controls and trajectories")
    require([j["test"] for j in prior["tests"] if j["status"] != "finished"] ==
            ["reject_unsupported_carbon"], "retained first control failure")
    require(all(not j["test"].startswith("box_") for j in prior["tests"]), "first release halted")
    independent = [j for j in prior["tests"] if j["program"] == "reference"]
    controls, matrix, refs, data = [], [], {}, {}
    for job in runs["tests"] + independent:
        suite, test = job["program"], job["test"]
        expected.remove((suite, test))
        rust = suite != "reference"
        origin = runs if rust else prior
        prefix = "om26-ciib-" + origin["build"]["plan"][:10] + "-"
        leaf = test.replace("_", "-") if rust else "rk4-" + test
        require(job["workflow"] == prefix + leaf + ".1", "workflow name")
        require(job["status"] == "finished" and job["start"] >= origin["end"], "ordering")
        (matrix if test.startswith("box_") else controls).append(
            job["start"] if test.startswith("box_") else job["end"])
        text = job["progress"]
        lines = job["receipt"].splitlines()
        require(digest(job["command"].encode()) + "  execute.sh" in lines, "command")
        require(str(2 << 30) in lines and "max 100000" in lines, "recorded cgroup")
        require(lines[-3:] == ["status 0", digest(text.encode()) + "  progress",
                              digest(job["error"].encode()) + "  error"], "receipt")
        if rust:
            require(programs[suite]["packed"] + "  unit.xz" in lines, "transfer")
            require(programs[suite]["executable"] + "  unit" in lines, "executable")
            require(f"./unit --exact {test} --nocapture" in job["command"], "command")
            require("test " + test + " ... " in text and "1 passed; 0 failed" in text, "result")
            data[test] = [row.split(" ... ")[-1].split() for row in text.splitlines()]
        else:
            for file in ("reference.py", "measure.py", "reduce.py"):
                require(digest(Path(file).read_bytes()) + "  " + file in lines, "analysis source")
            label, n = test.split("-")
            require(f"python3 -B reference.py {label} {n}" in job["command"], "reference command")
            ref = json.loads(text)
            require((ref["case"], ref["steps"]) == (label, int(n)), "reference inventory")
            refs[test] = ref
    require(not expected and len(matrix) == 8 and max(controls) <= min(matrix), "gate order")
    return data, refs


def opacity(density, temperature, length):
    """Goldsmith et al. (2012), Eqs. 14–15 with a normalized Doppler core."""
    wavelength = D("6.62607015e-34") * C / (KB * GAP)
    column = density * length * Z / (12 * MP)
    doppler = (2 * KB * temperature / (12 * MP)).sqrt()
    return 2 * A * wavelength**3 * column / (8 * PI * PI.sqrt() * doppler)


def rows(data, test, key):
    return [r[1:] for r in data[test] if r and r[0] == key]


def unique(data, test, key):
    row, = rows(data, test, key)
    return row


def close(actual, target):
    return abs(actual / target - 1)


def floats(row):
    return {k:float(v) for k, v in row.items()}


def history(data, refs, label):
    z0, initial = {"cool": (D(12), D(400)), "heat": (D(48), D(110))}[label]
    coarse, fine = (refs[label + "-" + str(k)] for k in (128, 256))
    rk = {key: close(D(coarse[key]), D(fine[key])) for key in ("u", "seconds", "transfer")}
    require(max(rk.values()) <= D("1e-10"), "RK4 refinement")
    result = []
    means = []
    for side, n in [(4, 4), (4, 8), (4, 16), (8, 16)]:
        test = f"box_{label}_{side}_{n}"
        start = unique(data, test, "START")
        mesh, steps, redshift, t0, a0, m0, z_mass0, e0 = map(D, start)
        require((mesh, steps, redshift, t0) == (side, n, z0, initial), "selection")
        require(close(a0, D(fine["a0"])) <= D("1e-14"), "starting scale factor")
        require(close(m0, RHO * WIDTH**3) <= D("1e-10") and
                close(z_mass0 / m0, Z) <= D("1e-10"), "initial masses")
        u0 = e0 * 10**6 / (m0 * a0**2)
        require(close(u0, D(fine["u0"])) <= D("1e-10"), "initial energy")
        path = rows(data, test, "BOX")
        require(len(path) == n, "endpoint inventory")
        drift_m = drift_z = ledger = t_spread = rho_spread = density_error = D(0)
        highest, lowest = RHO0 / D(fine["a0"])**3, t0
        for expected, line in enumerate(path, 1):
            values = list(map(D, line))
            require(all(x.is_finite() for x in values), "finite data")
            (k, a, seconds, m, metal, u, loss, closure, t_min, temp, t_max, rho_min, rho,
             rho_max, cool, heat, scaled, formed, drawn, sfr, stars) = values
            require(k == expected and close(a, a0 * (1 + D(".02")*expected/n)) <= D("1e-14"), "clock")
            require(seconds > 0 and min(cool, heat) >= 0, "positive magnitudes")
            require((loss > 0 if label == "cool" else loss < 0), "transfer direction")
            require((formed, drawn, sfr, stars) == (0, 0, 0, 0), "ordinary gas")
            require(close((cool - heat) * 10**6 / m0, loss) <= D("1e-10"), "radiative ledger")
            drift_m = max(drift_m, close(m, m0))
            drift_z = max(drift_z, close(metal, z_mass0))
            ledger = max(ledger, closure, abs(m * u * a**2 / 10**6 - e0 - scaled) / e0)
            t_spread = max(t_spread, close(t_min, temp), close(t_max, temp))
            rho_spread = max(rho_spread, close(rho_min, rho), close(rho_max, rho))
            density_error = max(density_error, close(rho, RHO0 / a**3))
            highest = max(highest, rho_max)
            lowest = min(lowest, t_min)
            require(100 <= t_min <= t_max <= 2000, "atomic interval")
        tau = opacity(highest, lowest, WIDTH * LENGTH * a)
        require(tau < D("0.1"), "optically thin column")
        require(max(drift_m, drift_z) <= D("1e-10") and ledger <= D("1e-8"), "conservation")
        require(max(t_spread, rho_spread) <= D("1e-6"), "uniformity")
        endpoint = dict(u=u, transfer=loss, temperature=temp, density=rho, seconds=seconds)
        errors = {key:close(v, D(fine[key])) for key, v in endpoint.items()}
        require(max(density_error, errors["seconds"]) <= D("1e-9"), "time and density")
        if n == 16:
            require(max(errors["u"], errors["temperature"]) <= D("1e-3"), "thermal endpoint")
            require(errors["transfer"] <= D("0.02"), "integrated transfer")
        means.append(endpoint)
        result.append(dict(side=side, steps=n, final=floats(endpoint), errors=floats(errors),
                           max_gas_drift=float(drift_m), max_carbon_drift=float(drift_z),
                           max_thermal_imbalance=float(ledger), max_density_error=float(density_error),
                           density_spread=float(rho_spread), temperature_spread=float(t_spread),
                           tau_upper=float(tau), stellar_mass=0, expected_sfr=0, hole_enabled=False))
    p = log2(abs((means[0]["u"] - means[1]["u"]) / (means[1]["u"] - means[2]["u"])))
    require(isfinite(p) and p >= 0.8, "order " + label)
    spatial = {key: close(means[2][key], means[3][key]) for key in ("temperature", "density")}
    require(max(spatial.values()) <= D("1e-6"), "resolution")
    return dict(order=p, resolution=floats(spatial), reference_change=floats(rk), levels=result)


def main(path):
    raw = Path(path).read_bytes()
    runs = json.loads(raw)
    previous = Path("first-controls.json").read_bytes()
    data, refs = inspect(runs, json.loads(previous))
    receipt, = {tuple(unique(data, name, "TABLE")) for name in data if name.startswith("box_")}
    version, policy, table, radiation, identity, *limits = receipt
    require(version == "C3tab002" and policy == "pristine-direct-positive-Cplus-ordinary-only", "policy")
    require(limits == ["no-extrapolation", "no-shielding", "ionized-zero-z0"], "limits")
    require(radiation == "0" * 64 and re.fullmatch("[0-9a-f]{64}", table), "table and UV")
    from hashlib import sha256
    domain = b"C3tab002/pristine-direct/positive-Cplus/ordinary-only/no-shielding/ionized-zero-z0/"
    require(sha256(domain + bytes.fromhex(table)).hexdigest() == identity, "policy digest")
    zero, low, high, rate, total = map(float, unique(data, "mixed_source", "MIXED"))
    require(zero <= 1e-11 and high > low > 0 and max(rate, total) <= 1e-6, "mixture")
    require(len(rows(data, "reject_unsupported_carbon", "REJECT")) == 6, "domain cases")
    threshold, cooled, elapsed = map(float, unique(data, "pristine_direct", "PRISTINE"))
    density, same, wind = map(float, unique(data, "configured_g3_threshold", "G3"))
    require(wind < density < same == threshold, "G3 wind and thermal thresholds")
    formed, metals, sn, stars = map(float, unique(data, "reject_fresh_dense_enrichment", "ENRICH"))
    require(min(formed, metals, sn) > 0, "direct G3 enrichment")
    before, after = map(float, unique(data, "collective_carbon_restart", "RESTART"))
    require(after > before > 0 and min(cooled, elapsed, threshold) > 0, "direct and restart")
    results = dict(revision=runs["build"]["revision"], runs=digest(raw), previous=digest(previous),
                   density_probe=density, threshold_wind_kg_m3=wind, table=table, identity=identity,
                   direct_enrichment=dict(formed=formed, metals=metals, supernovae=sn, stars=int(stars)),
                   threshold_kg_m3=threshold, restart_cooled=[before, after], tests=len(data), rk4=len(refs),
                   mixed=dict(pristine=zero, low=low, high=high, cell_error=rate, ledger_error=total))
    for label in ("cool", "heat"):
        results[label] = history(data, refs, label)
    print(json.dumps(results, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(sys.argv[1])
