#!/usr/bin/env python3
"""Check the first hydro interval using measured plane states and face ledgers."""

import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path


PAIR = Path(__file__).resolve().parents[1] / "paired-impulse"
GAMMA = 5 / 3
MEAN = 0.16 * 3 / (8 * math.pi)
K0 = 0.018 ** 2 / (GAMMA * MEAN ** (GAMMA - 1))
D = 0.25 / 0.4


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(text, policy, n, dt):
    lines = text.splitlines()
    require(len(lines) == 4 * n + 2 and lines[-1] == f"END {n}", "incomplete face record")
    header = lines[0].split()
    require(len(header) == 4 and header[:3] == ["C2_FACE_AUDIT_V1", policy, str(n)]
            and float(header[3]) == dt and 0 < dt < math.inf, "wrong case or interval")

    def read(index, prefix, size):
        tokens = lines[index].split()
        require(tokens[:len(prefix)] == prefix and len(tokens) == len(prefix) + size,
                f"row {index} does not match {prefix}")
        values = tuple(map(float, tokens[len(prefix):]))
        require(all(map(math.isfinite, values)), "nonfinite face record")
        return values

    states = [[read(1 + k * n + i, [tag, str(i)], 5) for i in range(n)]
              for k, tag in enumerate(("OPEN", "PREDICT", "ACCEPT"))]
    faces = [read(1 + 3 * n + i, ["RIGHT", str(i), str(n * n)], 20) for i in range(n)]
    return states, [[row[j:j + 5] for row in faces] for j in range(0, 20, 5)]


def smooth(x):
    """Instantaneous positive-x flux per unit area, before the opening kick."""
    lo, hi = 0., 1.
    for _ in range(60):
        u = 0.5 * (lo + hi)
        if u + D * math.sin(math.tau * u) / math.tau < x:
            lo = u
        else:
            hi = u
    u = x if x in (0., 0.5, 1.) else 0.5 * (lo + hi)
    rho = MEAN / (1 + D * math.cos(math.tau * u))
    q = 0. if u == x else 0.5 * D * math.sin(math.tau * u) / math.tau
    p = K0 * rho ** GAMMA
    return (rho * q, rho * q * q + p, 0., 0., q * (0.5 * rho * q * q + GAMMA * p / (GAMMA - 1)))


def pressure(state, n):
    mass, *momentum, energy = state
    require(mass > 0, "nonpositive mass")
    p = n * (GAMMA - 1) * (energy - 0.5 * math.fsum(j * j for j in momentum) / mass)
    require(0 < p < math.inf, "nonpositive or invalid pressure")
    return p


def entropy(state, n):
    return pressure(state, n) / (n * state[0]) ** GAMMA


def weights(a, b, n, k):
    """Divided differences of resolved kinetic energy and adiabatic heat."""
    ma, mb = a[0], b[0]
    qa, qb = ([j / s[0] for j in s[1:4]] for s in (a, b))
    heat = lambda m: k * (n * m) ** GAMMA / (n * (GAMMA - 1))
    delta = (mb - ma) / ma
    slope = GAMMA if delta == 0 else math.expm1(GAMMA * math.log1p(delta)) / delta
    h = heat(ma) / ma * slope
    wm = 0.5 * math.fsum(x * y for x, y in zip(qa, qb)) - h
    w = (wm, *(-0.5 * (x + y) for x, y in zip(qa, qb)), 1.)
    return [v / heat(mb) for v in w], (entropy(a, n) / k - 1) * heat(ma) / heat(mb)


def project(w, vector, scale):
    terms = [v * x * scale for v, x in zip(w, vector)]
    return dict(mass=terms[0], momentum=math.fsum(terms[1:4]), energy=terms[-1],
                total=math.fsum(terms))


def difference(a, b):
    return [x - y for x, y in zip(a, b)]


def attribute(i, a, b, n, k, old, pred, dt):
    w, opening = weights(a, b, n, k)
    result = dict(change=entropy(b, n) / k - 1, opening=opening)
    for name, j, sign in (("left", i - 1, 1), ("right", i, -1)):
        ref = smooth((j % n + 1) / n)
        side = {"smooth": project(w, ref, sign * dt),
                "old_minus_smooth": project(w, difference(old[j], ref), sign * dt)}
        if pred is not None:
            side["heun_correction"] = project(w, difference(pred[j], old[j]), sign * dt / 2)
        result[name] = side
    result["net"] = {term: math.fsum(result[side][term]["total"] for side in ("left", "right"))
                     for term in result["left"]}
    result["error"] = abs(math.fsum([opening, *result["net"].values(), -result["change"]]))
    require(result["error"] < 1e-10, "entropy attribution failed")
    return result


def balance(states, faces, dt):
    opening, predicted, accepted = states
    old, pred, euler, heun = faces
    n = len(opening)
    errors = []
    for i in range(n):
        for j in range(5):
            errors.extend((dt * old[i][j] - euler[i][j],
                           0.5 * dt * (old[i][j] + pred[i][j]) - heun[i][j]))
            for stage, transfer in ((predicted, euler), (accepted, heun)):
                errors.append(math.fsum([stage[i][j], -opening[i][j],
                                         transfer[i][j], -transfer[i - 1][j]]))
    for stage in (predicted, accepted):
        for j in range(5):
            errors.append(math.fsum(s[j] - o[j] for s, o in zip(stage, opening)))
    require(all(abs(e) < 1e-12 for e in errors), "face or plane balance failed")
    return max(map(abs, errors))


def upwind(specific, rates):
    return [face[0] * specific[i if face[0] >= 0 else (i + 1) % len(specific)]
            for i, face in enumerate(rates)]


def tracer(k, states, faces, dt):
    """Offline constant-specific-scalar control, using measured mass rates."""
    opening, predicted, accepted = states
    old, pred = faces[:2]
    base = [x * state[0] for x, state in zip(k, opening)]
    fo = upwind(k, old)
    kp = [(s + dt * (fo[i - 1] - fo[i])) / predicted[i][0] for i, s in enumerate(base)]
    fp = upwind(kp, pred)
    ka = [(s + 0.5 * dt * (fo[i - 1] - fo[i] + fp[i - 1] - fp[i])) / accepted[i][0]
          for i, s in enumerate(base)]
    error = max(abs(x / K0 - 1) for x in k + kp + ka)
    require(error < 1e-10, "passive entropy transport")
    return error


def audit(rows, states, faces):
    start, stop = rows
    dt = stop["tau"]
    opening, predicted, accepted = states
    old, pred, _, heun = faces
    n = len(opening)
    conserved = balance(states, faces, dt)
    k = [start[f"entropy_{i}"] for i in range(n)]
    matches = [math.fsum(abs(f[0]) for f in heun) - stop["mass_transport"]]
    euler, corrector = [], []
    for i in range(n):
        a, b, c = opening[i], predicted[i], accepted[i]
        for s in (a, b, c):
            require(max(abs(s[2]), abs(s[3])) < 1e-12, "transverse momentum")
            pressure(s, n)
        for state, row in ((a, start), (c, stop)):
            matches.extend([n * state[0] - row[f"rho_{i}"],
                            pressure(state, n) - row[f"pressure_{i}"],
                            (entropy(state, n) - row[f"entropy_{i}"]) / k[i]])
        euler.append(attribute(i, a, b, n, k[i], old, None, dt))
        corrector.append(attribute(i, a, c, n, k[i], old, pred, dt))
    changes = [r["change"] for r in corrector]
    matches.extend(x - y for x, y in zip(changes, reversed(changes)))
    require(all(abs(e) < 1e-10 for e in matches), "plane profile or symmetry mismatch")
    i = min(range(n // 2), key=changes.__getitem__)
    return dict(plane=i, euler=euler[i], heun=corrector[i], below=sum(x < -1e-10 for x in changes),
                max_balance=conserved, max_profile=max(map(abs, matches)),
                max_attribution=max(r["error"] for r in euler + corrector),
                max_passive=tracer(k, states, faces, dt))


def zero_kick(coarse, fine, i):
    """Two-point sensitivity with the fine clock's weights and duration fixed."""
    (rows0, _, faces0), (rows1, states, faces1) = coarse, fine
    h0, h1 = [2 * ((a["a"] * b["a"]) ** 0.25 - math.sqrt(a["a"]))
              for a, b in (rows0, rows1)]
    require(h0 > h1 > 0, "wrong kick factors")
    n = len(states[0])
    w, _ = weights(states[0][i], states[2][i], n, rows1[0][f"entropy_{i}"])
    result = {}
    for name, j, sign in (("left", i - 1, 1), ("right", i, -1)):
        face = [(h0 * y - h1 * x) / (h0 - h1) for x, y in zip(faces0[0][j], faces1[0][j])]
        ref = smooth((j % n + 1) / n)
        result[name] = project(w, difference(face, ref), sign * rows1[1]["tau"])
    result["net"] = result["left"]["total"] + result["right"]["total"]
    return result


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    spec = importlib.util.spec_from_file_location("paired_impulse_reader", PAIR / "check.py")
    paired = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paired)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--case", choices=paired.CASES)
    args = parser.parse_args()
    base = paired.archived()
    seals = json.loads((PAIR / "rows/provenance.json").read_text())["runs"]
    results, data = {}, {}
    for key in ([args.case] if args.case else paired.CASES):
        policy, n, count = paired.CASES[key]
        csv, flux = (args.directory / f"{key}.{ext}" for ext in ("csv", "flux"))
        original = PAIR / "rows" / csv.name
        require(digest(original) == seals[key]["archived_sha256"], "changed paired archive")
        verdict = paired.check(csv, base[key], n, count)
        previous = paired.check(original, base[key], n, count)
        require(verdict["physical_pass"] == previous["physical_pass"], "changed physical verdict")
        rows, saved = (paired.rows(p.read_text().splitlines()) for p in (csv, original))
        replay = max(abs(a[k] - b[k]) for a, b in zip(rows, saved) for k in b)
        require(replay < 1e-10, "paired replay changed")
        states, faces = parse(flux.read_text(), policy, n, rows[1]["tau"])
        data[policy, n, count] = (rows, states, faces)
        report = audit(rows, states, faces)
        require(abs(report["heun"]["change"] + 1 - verdict["minimum_k"]) < 1e-10,
                "wrong minimum plane")
        results[key] = dict(**report, paired=verdict, max_replay=replay,
                            csv_sha256=digest(csv), flux_sha256=digest(flux),
                            identical_csv=digest(csv) == digest(original))
    if not args.case:
        for (policy, n, count), fine in data.items():
            if count == 384:
                row = results[f"{policy}-{n}-384"]
                row["zero_kick_minus_smooth"] = zero_kick(data[policy, n, 192], fine, row["plane"])
    print(json.dumps(dict(accounting_pass=True, cases=results,
                          physical_pass=all(r["paired"]["physical_pass"] for r in results.values())),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
