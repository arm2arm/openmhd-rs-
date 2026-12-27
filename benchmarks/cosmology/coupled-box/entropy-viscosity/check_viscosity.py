"""Reconstruct the conservative viscosity from the previous face measurements."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent / "entropy-faces"
PAIR = HERE.parent / "paired-impulse"
GAMMA = 5 / 3
K0 = 0.018**2 / (GAMMA * (0.16 * 3 / (8 * math.pi))**(GAMMA - 1))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compare(actual, expected, label, tol=1e-14):
    require(len(actual) == len(expected) and all(abs(x - y) < tol for x, y in zip(actual, expected)),
            f"{label} mismatch: {actual} vs {expected}")


def thermal(row):
    return row[4] - math.fsum(p*p for p in row[1:4]) / (2 * row[0])


def bound(row, n):
    return K0 * (row[0] * n)**GAMMA / ((GAMMA - 1) * n)


def project(states):
    """Build antisymmetric face impulses and energy transfers from the incoming planes."""
    n = len(states)
    require(n >= 3 and all(s[0] > 0 and thermal(s) > 0 for s in states), "bad input plane")
    q = [s[1] / s[0] for s in states]
    edges = [(i, (i + 1) % n) for i in range(n)]
    weight = [min(states[i][0], states[j][0]) / 2 for i, j in edges]
    jump = [q[i] - q[j] for i, j in edges]
    available = [a * w*w for a, w in zip(weight, jump)]
    planes, rates, ratios = [], [], []
    for i, s in enumerate(states):
        b, h = bound(s, n), thermal(s)
        d = max(b - h, 0.)
        scale = available[i-1] + available[i]
        require(8*d <= scale, f"certificate failed in plane {i}")
        ratio = 8*d / scale if d else 0.
        ratios.append(ratio)
        rates.append(ratio / 2)
        planes.append((b, h, d, scale, rates[-1]))
    faces = []
    for i, j in edges:
        coefficient = weight[i] * max(rates[i], rates[j])
        impulse = coefficient * jump[i]
        faces.append((weight[i], coefficient, impulse, impulse * (q[i] + q[j]) / 2))
    changes, fractions = [], []
    for i, s in enumerate(states):
        left, right = faces[i-1], faces[i]
        momentum = left[2] - right[2]
        work = left[3] - right[3]
        load = left[1] + right[1]
        heat = (left[1] * jump[i-1]**2 + right[1] * jump[i]**2 - momentum**2 / s[0]) / 2
        require(0 <= load <= s[0]/2 and heat + 1e-14 >= planes[i][2], "viscosity bound")
        planes[i] += (load, heat)
        fractions.append(load / s[0])
        changes.append((0., momentum, 0., 0., work))
    return planes, faces, changes, (max(ratios), max(fractions))


def parse(text, policy, n, dt):
    lines = text.splitlines()
    require(len(lines) == 4*n + 2, "wrong ledger length")

    def read(index, prefix, length):
        tokens = lines[index].split()
        require(tokens[:len(prefix)] == prefix and len(tokens) == len(prefix) + length,
                f"row {index} labels")
        values = tuple(map(float, tokens[len(prefix):]))
        require(all(map(math.isfinite, values)), "nonfinite ledger")
        return values

    header = read(0, ["C2_ENTROPY_VISCOSITY_V1", policy, str(n)], 2)
    compare(header, (dt, K0), "controls")
    blocks = [[read(1 + k*n + i, [tag, str(i)], size) for i in range(n)]
              for k, (tag, size) in enumerate([("BEFORE", 5), ("AFTER", 5),
                                               ("PLANE", 7), ("RIGHT", 4)])]
    return *blocks, read(-1, ["END", str(n)], 2)


def ledger(text, policy, n, dt, archived):
    before, after, planes, faces, peaks = parse(text, policy, n, dt)
    baseline, expected, changes, maxima = project(archived)
    compare(peaks, maxima, "certificate maxima", 1e-10)
    for i, (s, t) in enumerate(zip(before, after)):
        compare(s, archived[i], "hydro state")
        compare(faces[i], expected[i], "shared face")
        compare(planes[i][:4] + planes[i][5:], baseline[i][:4] + baseline[i][5:], "heat")
        compare(planes[i][4:5], baseline[i][4:5], "coefficient", 1e-10)
        compare([a-b for a, b in zip(t, s)], changes[i], "plane change")
        compare([thermal(t) - thermal(s)], [planes[i][-1]], "actual heat gain")
        require(t[0] == s[0] and t[2:4] == s[2:4] and thermal(t) > 0, "unchanged channels")
    totals = lambda states: [math.fsum(col) for col in zip(*states)]
    compare(totals(before), totals(after), "global conservation")
    heat = math.fsum(thermal(t)-thermal(s) for s, t in zip(before, after))
    kinetic = math.fsum(s[4]-thermal(s) for s in before)
    internal = math.fsum(thermal(s) for s in before)
    require(min(kinetic, internal) > 0 and heat >= 0, "initial energy")
    stats = dict(max_certificate=peaks[0], max_mixing_fraction=peaks[1],
                 required_heat=math.fsum(s[2] for s in planes), dissipated=heat,
                 fraction_kinetic=heat/kinetic, fraction_thermal=heat/internal,
                 max_dq=max(abs(c[1]/s[0]) for c, s in zip(changes, before)))
    return after, changes, stats


def endpoint(initial, new, reference, n, dt, count, after, changes, extra):
    """Use the unpaired endpoint as a second reconstruction of the closing work."""
    start, old = reference
    require(new.keys() == initial.keys() == old.keys() | extra and all(initial[k] == 0 for k in extra),
            "columns")
    compare([initial[k] for k in start], list(start.values()), "entry state", 1e-10)
    unchanged = ["a", "tau", "gas_energy", "gas_work", "face_work", "mass_transport",
                 "dm_kinetic", "layer_energy", "gas_mass", "dm_mass", "gas_force", "cfl"]
    unchanged += [f"{k}_{i}" for i in range(n) for k in ("rho", "dm_x", "dm_q")]
    compare([new[k] for k in unchanged], [old[k] for k in unchanged], "first transport", 1e-10)
    require(abs(new["a"] - 0.25 * 2.5**(1 / count)) < 1e-14 and new["tau"] == dt
            and min(new["min_p"], new["min_rho"]) > 0 and 0 < new["cfl"] <= 1, "time or positivity")
    require(max(abs(new[k]) for k in ("momentum", "net_force", "pair_identity",
                                      "face_error", "kick_residual")) < 1e-10, "net balance")
    require(all(abs(new[k] / initial[k] - 1) < 1e-10 for k in ("gas_mass", "dm_mass")), "mass")
    total = lambda row: row["gas_energy"] + row["dm_kinetic"] + row["a"]*row["layer_energy"]
    expansion = (new["a"] - start["a"]) * (new["layer_energy"] + start["layer_energy"]) / 2
    compare([new["expansion_work"], total(new)-total(start), new["gas_work"],
             new["gas_energy"]-start["gas_energy"]],
            [expansion, expansion+new["energy_defect"], new["face_work"], new["gas_work"]],
            "energy and work", 1e-11)
    require(all(new[k] >= 0 for k in extra)
            and max(new["corrected_heat_l1"], new["impulse_imbalance_l1"]) < 1e-14,
            "reflected impulse")
    impulses, nominal, transfer, entropy, thermal_energy, lower = [], [], [], [], [], []
    for i, (state, delta) in enumerate(zip(after, changes)):
        rho, q, p, k = (new[f"{field}_{i}"] for field in ("rho", "q", "pressure", "entropy"))
        m = rho / n
        h = p / (n * (GAMMA - 1))
        require(min(m, p, k) > 0 and abs(k / (p / rho**GAMMA) - 1) < 1e-10, "endpoint primitive")
        compare([m, h], [state[0], thermal(state)], "closing heat")
        q0 = old[f"q_{i}"]
        trial = q0 + delta[1] / m
        # The old closing kick applied exactly the same measured work.
        old_energy = old[f"pressure_{i}"] / (n * (GAMMA - 1)) + m*q0*q0/2
        compare([h + m*q*q/2], [old_energy + delta[4]], "plane energy")
        impulses.append(m*(q - trial))
        nominal.append(m*trial - state[1])
        transfer.append(m*(q*q - trial*trial)/2)
        entropy.append(k / initial[f"entropy_{i}"])
        thermal_energy.append(h)
        lower.append(bound(state, n))
    for i in range(n // 2):
        compare([impulses[i]], [-impulses[-i-1]], "pair symmetry")
    compare([math.fsum(map(abs, values)) for values in (impulses, nominal, transfer)],
            [new[k] for k in ("impulse_change_l1", "closing_impulse_l1", "original_heat_l1")],
            "closing diagnostics")
    ratio = math.fsum(thermal_energy) / math.fsum(lower)
    return dict(minimum_k=min(entropy), central_k=sum(entropy[n//2-1:n//2+1])/2,
                min_pressure=new["min_p"], thermal_ratio=ratio,
                physical_pass=min(ratio, min(entropy)) >= 1 - 1e-10)


def review(directory):
    paired = load(PAIR / "check.py")
    audit = load(AUDIT / "audit.py")
    baseline = paired.archived()
    pins = json.loads((AUDIT / "results.json").read_bytes())["cases"]
    results = {}
    for key, (policy, n, count) in paired.CASES.items():
        path = AUDIT / "rows" / (key + ".flux")
        csv = AUDIT / "rows" / (key + ".csv")
        require(digest(path) == pins[key]["flux_sha256"] and digest(csv) == pins[key]["csv_sha256"],
                "changed initial ledger")
        verdict = paired.check(csv, baseline[key], n, count)
        require(not verdict["physical_pass"], "expected earlier entropy failure")
        dt = paired.rows(csv.read_text().splitlines())[1]["tau"]
        states, _ = audit.parse(path.read_text(), policy, n, dt)
        record = directory / (key + ".visc")
        output = directory / (key + ".csv")
        after, changes, stats = ledger(record.read_text(), policy, n, dt, states[-1])
        initial, new = paired.rows(output.read_text().splitlines())
        final = endpoint(initial, new, baseline[key], n, dt, count, after, changes, paired.EXTRA)
        results[key] = dict(**stats, **final, original_minimum_k=verdict["minimum_k"],
                            csv_sha256=digest(output), ledger_sha256=digest(record))
    return dict(accounting_pass=True, physical_pass=all(v["physical_pass"] for v in results.values()),
                cases=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    report = review(parser.parse_args().directory)
    print(json.dumps(report, indent=2, allow_nan=False))
    raise SystemExit(int(not report["physical_pass"]))
