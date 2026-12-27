#!/usr/bin/env python3
"""Reconstruct the short paired layer histories at one common expansion factor."""

import argparse
import csv
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path


OLD = Path(__file__).resolve().parents[1] / "entropy-viscosity"
STOPS = {192: 1, 384: 2}
CASES = {f"{policy}-{rule}-{n}-{count}": (policy, rule, n, count)
         for policy in ("drift", "linear") for rule in ("full", "scaled")
         for n in (8, 16, 32) for count in STOPS}
GAMMA = 5 / 3
MEAN = 3 / (8 * math.pi)
K0 = 0.018**2 / (GAMMA * (0.16 * MEAN)**(GAMMA - 1))
RADIUS = 2.8 / 16
PAIRED = ("original_heat_l1", "corrected_heat_l1", "closing_impulse_l1",
          "impulse_change_l1", "impulse_imbalance_l1")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def check(got, expected, label, tol=1e-14):
    require(len(got) == len(expected) and all(abs(x-y) < tol for x, y in zip(got, expected)),
            f"{label}: {got} vs {expected}")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def factors(j, count):
    """Analytic Einstein–de Sitter integrals, bisecting the kick in log(a)."""
    a = 0.25 * 2.5**((j-1) / count)
    b = 0.25 * 2.5**(j / count)
    mid = (a*b)**0.25
    return a, b, 2*(mid-math.sqrt(a)), 2*(1/math.sqrt(a)-1/math.sqrt(b)), 2*(math.sqrt(b)-mid)


class Reader:
    def __init__(self, text):
        self.lines = iter(text.splitlines())

    def row(self, prefix, size):
        fields = next(self.lines, "").split()
        tags = prefix.split()
        require(fields[:len(tags)] == tags and len(fields) == len(tags) + size, f"expected {prefix}")
        values = tuple(map(float, fields[len(tags):]))
        require(all(map(math.isfinite, values)), f"nonfinite {prefix}")
        return values

    def block(self, tag, n, size):
        return [self.row(f"{tag} {i}", size) for i in range(n)]

    def end(self, tag, size=0):
        result = self.row(tag, size)
        require(next(self.lines, None) is None, "trailing ledger data")
        return result


def parse(text, policy, rule, n, count, *, stop=None):
    if stop is None:
        stop = STOPS[count]
    require(type(stop) is int and stop > 0 and stop * 192 == count, "wrong common endpoint")
    stream = Reader(text)
    check(stream.row(f"C2_COMMON_VISCOSITY_V1 {policy} {rule} {n} {count}", 1), [K0], "K0")
    steps = []
    for j in range(1, stop+1):
        step = {"STEP": stream.row(f"STEP {j}", 5)}
        check(step["STEP"], factors(j, count), "clock")
        for tag in ("START", "FIELD0", "OPEN", "FLUX", "BEFORE", "AFTER"):
            step[tag] = stream.block(tag, n, 8 if tag == "FIELD0" else 5)
        step["SCALE"] = stream.row("SCALE", 2)
        for tag, size in (("PLANE", 10), ("RIGHT", 4), ("FIELD1", 8), ("KICK", 5), ("FINAL", 5)):
            step[tag] = stream.block(tag, n, size)
        stream.row(f"DONE {j}", 0)
        if steps:
            require(step["START"] == steps[-1]["FINAL"] and step["FIELD0"] == steps[-1]["FIELD1"],
                    "discontinuous interval")
        steps.append(step)
    stream.end(f"END {len(steps)}")
    return steps


def rows(path, stop):
    lines = path.read_text().splitlines()
    reader = csv.reader(lines)
    names = next(reader, [])
    require(names and len(set(names)) == len(names) and len(lines) == stop + 2, "CSV inventory")
    data = []
    for j, values in enumerate(reader):
        require(len(values) == len(names), "CSV width")
        record = dict(zip(names, map(float, values)))
        require(record["step"] == j and all(map(math.isfinite, record.values())), "CSV step")
        data.append(record)
    require(len(data) == stop + 1, "truncated CSV")
    return data


def thermal(state):
    m, x, y, z, energy = state
    require(m > 0, "nonpositive mass")
    h = energy - (x*x + y*y + z*z)/(2*m)
    require(0 < h < math.inf, "nonpositive thermal energy")
    return h


def bound(m, n):
    return K0 * (n*m)**GAMMA / ((GAMMA-1)*n)


def project(states, rule, *, bounds=None):
    """Construct the unscaled face pair first, then solve the common heat constraint."""
    n = len(states)
    require(n >= 3 and rule in ("full", "scaled"), "invalid projection")
    heat = [thermal(u) for u in states]
    mass = [u[0] for u in states]
    q = [u[1]/u[0] for u in states]
    if bounds is None:
        bounds = [bound(m, n) for m in mass]
    else:
        require(len(bounds) == n and all(0 < b < math.inf for b in bounds), "invalid heat bounds")
    deficit = [max(b-h, 0.) for b, h in zip(bounds, heat)]
    edges = [(i, (i+1) % n) for i in range(n)]
    capacity = [min(mass[i], mass[j])/2 for i, j in edges]
    jump = [q[i]-q[j] for i, j in edges]
    supply = [w*dq*dq for w, dq in zip(capacity, jump)]
    shear = [supply[i-1]+supply[i] for i in range(n)]
    require(all(8*d <= s for d, s in zip(deficit, shear)), "infeasible local shear")
    ratio = [4*d/s if d else 0. for d, s in zip(deficit, shear)]
    full = [capacity[i]*max(ratio[i], ratio[j]) for i, j in edges]
    impulses = [w*dq for w, dq in zip(full, jump)]
    coefficients = []
    for i, d in enumerate(deficit):
        a = (full[i-1]*jump[i-1]**2 + full[i]*jump[i]**2)/2
        b = (impulses[i-1]-impulses[i])**2 / (2*mass[i])
        square = a*a - 4*b*d
        require(square >= 0 and (not d or a > 0), "infeasible heat root")
        root = 2*d/(a+math.sqrt(square)) if d else 0.
        require(0 <= root <= 1, "root outside certificate")
        coefficients.append((a, b, root))
    minimum = max(c[2] for c in coefficients)
    scale = minimum if rule == "scaled" else 1.
    faces = [(capacity[i], scale*full[i], scale*impulses[i], scale*impulses[i]*(q[i]+q[j])/2)
             for i, j in edges]
    planes = []
    for i, (a, b, root) in enumerate(coefficients):
        load = faces[i-1][1] + faces[i][1]
        gain = scale*(a-scale*b)
        require(0 <= load <= mass[i]/2 and gain >= deficit[i]-1e-10*bounds[i],
                "heat or mixing certificate")
        planes.append((bounds[i], heat[i], deficit[i], shear[i], ratio[i],
                       load, gain, a, b, root))
    return (minimum, scale), planes, faces


def exchange(step, rule, *, verify_bounds=None):
    before, after = step["BEFORE"], step["AFTER"]
    bounds = None if verify_bounds is None else verify_bounds(before, step["PLANE"])
    scales, planes, faces = project(before, rule, bounds=bounds)
    check(step["SCALE"], scales, "common scale", 1e-10)
    gains, speeds = [], []
    for i, u in enumerate(before):
        actual = step["PLANE"][i]
        ref = planes[i]
        check(actual[:4]+actual[5:9], ref[:4]+ref[5:9], "heat coefficients")
        check((actual[4], actual[9]), (ref[4], ref[9]), "ratio or root", 1e-10)
        check(step["RIGHT"][i], faces[i], "viscous transfer")
        v = after[i]
        require(u[0] == v[0] and u[2:4] == v[2:4], "viscosity changed mass or transverse impulse")
        check((v[1]-u[1], v[4]-u[4]), [faces[i-1][k]-faces[i][k] for k in (2, 3)],
              "viscous exchange")
        gain = thermal(v)-thermal(u)
        check([gain], [ref[6]], "measured heat")
        require(gain >= ref[2]-1e-10*ref[0], "measured heat deficit")
        gains.append(gain)
        speeds.append(abs((v[1]-u[1])/u[0]))
    check([math.fsum(c) for c in zip(*after)], [math.fsum(c) for c in zip(*before)],
          "viscous conservation")
    return dict(minimum_scale=scales[0], scale=scales[1], required_heat=math.fsum(p[2] for p in planes),
                dissipated=math.fsum(gains), max_dq=max(speeds),
                max_certificate=max(2*p[4] for p in planes),
                max_mixing_fraction=max(p[5]/u[0] for p, u in zip(planes, before)))


def point(d):
    """Average 2π(|d|-d²-1/6) over the line-of-sight projection of spline shells."""
    x = math.remainder(d, 1.)
    r = abs(x)
    if r >= RADIUS:
        distance, slope = r, 1.
    else:
        # A shell of radius uR has a uniform projection between -uR and uR.
        # For |x| < uR its mean absolute distance is (x²+(uR)²)/(2uR).
        t = r/RADIUS

        def partial(power):
            def polynomial(z, coeff):
                return math.fsum(c*z**k/k for k, c in enumerate(coeff, 3+power))
            inner = (32, 0, -192, 192)
            outer = (64, -192, 192, -64)
            if t <= 0.5:
                return polynomial(t, inner)
            return polynomial(0.5, inner) + polynomial(t, outer) - polynomial(0.5, outer)

        enclosed = partial(0)
        tail = (14/5 - partial(-1)) / RADIUS
        distance = r*enclosed + (r*r*tail + RADIUS*(31/70 - partial(1)))/2
        slope = enclosed + r*tail
    # One-dimensional variance is one third of the 9/40 radial moment.
    potential = 2*math.pi*(distance-x*x-3*RADIUS**2/40-1/6)
    acceleration = 2*math.pi*(2*x - math.copysign(slope, x))
    return potential, acceleration


@lru_cache(maxsize=16384)
def kernel(d, n, layers):
    """Average the point potential over one or two cell widths.

    Split the box or triangular weight at every polynomial breakpoint.
    Five-point Gauss–Legendre integrates each resulting degree ≤ 9 piece.
    """
    if layers == 0:
        return point(d)
    d = math.remainder(d, 1.)
    span = layers/(2*n)
    cuts = [-span, 0., span]
    cuts.extend(x-d for x in (-RADIUS, -RADIUS/2, 0., RADIUS/2, RADIUS)
                if -span < x-d < span)
    cuts.sort()
    nodes = ((0., 128/225), (-0.5384693101056831, 0.47862867049936647),
             (0.5384693101056831, 0.47862867049936647), (-0.906179845938664, 0.23692688505618908),
             (0.906179845938664, 0.23692688505618908))
    terms = []
    for lo, hi in zip(cuts, cuts[1:]):
        half = (hi-lo)/2
        for node, weight in nodes:
            dx = (hi+lo)/2 + half*node
            density = n if layers == 1 else n*(1-n*abs(dx))
            phi, g = point(d+dx)
            terms.append((weight*half*density*phi, weight*half*density*g))
    return tuple(map(math.fsum, zip(*terms)))


def field_check(gas, field):
    """Rebuild the force and potential at both species and each right face."""
    n = len(gas)
    sources = [((i+0.5)/n, s[0], 1) for i, s in enumerate(gas)]
    sources.extend((f[4], f[3], 0) for f in field)

    def sample(x, layers):
        pairs = [(m, kernel(x-y, n, layers+extra)) for y, m, extra in sources]
        return [math.fsum(m*pair[k] for m, pair in pairs) for k in (0, 1)]

    for i, (g, phi, psi, m, x, _, acc, potential) in enumerate(field):
        require(0 <= x < 1 and m > 0, "invalid DM state")
        check([m], [0.84*MEAN/n], "DM mass")
        check([phi, g], sample((i+0.5)/n, 1), "gas gravity", 1e-10)
        check([psi, g], [sample((i+1)/n, 0)[0], n*(field[i-1][2]-psi)], "face potential", 1e-10)
        check([potential, acc], sample(x, 0), "DM gravity", 1e-10)


def primitives(u, n):
    rho = u[0]*n
    p = (GAMMA-1)*n*thermal(u)
    return rho, u[1]/u[0], p, p/rho**GAMMA


def reflection(gas):
    for u, v in zip(gas, reversed(gas)):
        require(max(abs(u[2]), abs(u[3])) < 1e-10*u[0], "transverse momentum")
        check([u[0]/v[0], u[1]/u[0]+v[1]/v[0], thermal(u)/thermal(v)], [1., 0., 1.],
              "gas reflection", 1e-10)


def boundary(gas, field, row):
    n = len(gas)
    reflection(gas)
    field_check(gas, field)
    profile = [primitives(u, n) for u in gas]
    for i, (p, f) in enumerate(zip(profile, field)):
        x = f[4] - round(f[4]-i/n)
        keys = ("rho", "q", "pressure", "entropy", "dm_x", "dm_q")
        check([row[f"{key}_{i}"] for key in keys], (*p, x, f[5]), "CSV profile", 1e-10)
        other = field[-i % n]
        check([math.remainder(f[4]+other[4], 1.), f[5]+other[5], f[6]+other[6]],
              [0.]*3, "DM reflection", 1e-10)
    gas_mass = math.fsum(u[0] for u in gas)
    dm_mass = math.fsum(f[3] for f in field)
    force = math.fsum(u[0]*f[0] for u, f in zip(gas, field))
    net = force + math.fsum(f[3]*f[6] for f in field)
    momentum = math.fsum(u[1]+f[3]*f[5] for u, f in zip(gas, field))
    binding = math.fsum(u[0]*f[1]+f[3]*f[7] for u, f in zip(gas, field))/2
    energy = math.fsum(u[4] for u in gas)
    kinetic = math.fsum(f[3]*f[5]**2 for f in field)/2
    check([gas_mass, dm_mass], [0.16*MEAN, 0.84*MEAN], "layer masses")
    check([row["gas_energy"], row["dm_kinetic"], row["layer_energy"]],
          [energy, kinetic, binding], "energies")
    check([row["gas_mass"]/gas_mass, row["dm_mass"]/dm_mass], [1., 1.], "CSV masses", 1e-10)
    check([row[k] for k in ("gas_force", "net_force", "momentum", "min_p", "min_rho",
                            "max_acc", "max_speed")],
          [abs(force), abs(net), abs(momentum), min(p[2] for p in profile), min(p[0] for p in profile),
           max(max(abs(f[0]), abs(f[6])) for f in field),
           max(max(abs(p[1]), abs(f[5])) for p, f in zip(profile, field))], "diagnostics", 1e-10)
    require(max(abs(net), abs(momentum), abs(row["net_force"]), abs(row["momentum"]),
                abs(row["pair_identity"])) < 1e-10 and min(row["min_p"], row["min_rho"]) > 0,
            "net balance or positivity")
    require(all(row[k] == 0 for k in ("mesh_self", "tree", "groups", "covered")), "wrong field")
    for name, masses, coords in [("gas", [s[0] for s in gas], [(i+0.5)/n for i in range(n)]),
                                 ("dm", [f[3] for f in field], [f[4] for f in field])]:
        for key, func in (("cos", math.cos), ("sin", math.sin)):
            mode = math.fsum(m*func(math.tau*x) for m, x in zip(masses, coords))
            check([row[f"{name}_{key}"]], [2*mode/math.fsum(masses)], "mass mode", 1e-10)
    entropy = [p[3]/K0 for p in profile]
    ratio = math.fsum(map(thermal, gas))/math.fsum(bound(u[0], n) for u in gas)
    return dict(minimum_k=min(entropy), central_k=sum(entropy[n//2-1:n//2+1])/2,
                min_pressure=min(p[2] for p in profile), thermal_ratio=ratio,
                physical_pass=min(min(entropy), ratio) >= 1-1e-10)


def kicks(step, row):
    a, b, opening, dt, closing = step["STEP"]
    start, stop, after = step["START"], step["FINAL"], step["AFTER"]
    old, new, flux = step["FIELD0"], step["FIELD1"], step["FLUX"]
    n = len(start)
    phi, psi = [[(a*f[k]+b*g[k])/2 for f, g in zip(old, new)] for k in (1, 2)]
    for tag in ("OPEN", "BEFORE", "AFTER"):
        reflection(step[tag])
    nominal, residuals, works, trial = [], [], [], []
    for i, (u, v) in enumerate(zip(start, after)):
        f, g = old[i], new[i]
        # DM has the same opening, drift and physical closing force as usual.
        q = f[5]+opening*f[6]
        check([g[3]], [f[3]], "DM drift mass")
        check([math.remainder(g[4]-f[4]-dt*q, 1.), g[5]-q-closing*g[6]], [0., 0.],
              "particle position or momentum", 1e-10)
        first = u[0]*opening*f[0]
        debit = first*(u[1]+first/2)/u[0]
        opened = step["OPEN"][i]
        check(opened, (u[0], u[1]+first, u[2], u[3], u[4]+debit), "opening impulse")
        check(step["BEFORE"][i], [x+l-r for x, l, r in zip(opened, flux[i-1], flux[i])],
              "accepted hydro")
        left, right = flux[i-1][0], flux[i][0]
        work = left*(psi[i-1]-phi[i]) + right*(phi[i]-psi[i])
        pending = work-debit
        impulse = v[0]*closing*g[0]
        nominal.append(impulse)
        residuals.append(pending-impulse*(v[1]+impulse/2)/v[0])
        works.append(work)
        trial.append((v[1]+impulse)/v[0])
        receipt = step["KICK"][i]
        check(receipt[:2]+receipt[3:], (debit, impulse, pending, work), "kick receipt")
        check(stop[i], (v[0], v[1]+receipt[2], v[2], v[3], v[4]+pending), "closing impulse")
        check([thermal(stop[i])], [thermal(v)], "closing heat")

    changes, corrected, imbalance = [], [], []
    for i in range(n//2):
        j = n-1-i
        d = trial[i]-trial[j]
        inverse_mass = 1/after[i][0]+1/after[j][0]
        heat = residuals[i]+residuals[j]
        square = d*d+2*inverse_mass*heat
        require(square >= 0 and (d or not heat), "ambiguous reflected impulse")
        correction = 2*heat/(d+math.copysign(math.sqrt(square), d)) if heat else 0.
        for k, sign in ((i, 1), (j, -1)):
            actual = step["KICK"][k][2]
            change = actual-nominal[k]
            check([change], [sign*correction], "wrong paired root")
            changes.append(change)
            corrected.append(residuals[k] - change*(trial[k]+change/(2*after[k][0])))
        imbalance.append(changes[-2]+changes[-1])

    stats = [math.fsum(map(abs, values)) for values in
             (residuals, corrected, nominal, changes, imbalance)]
    check([row[k] for k in PAIRED], stats, "paired L1 statistics")
    require(all(row[k] >= 0 for k in PAIRED) and min(row[PAIRED[i]] for i in (0, 2, 3)) > 0
            and max(stats[1], stats[4], row["corrected_heat_l1"], row["impulse_imbalance_l1"]) < 1e-14,
            "paired impulse residual")
    check([row["face_work"], row["mass_transport"]],
          [math.fsum(works), math.fsum(abs(f[0]) for f in flux)], "mass transfer or work")


def accounting(old, row, step):
    a, b, _, dt, _ = step["STEP"]
    check([old["a"], row["a"], row["tau"]-old["tau"]], [a, b, dt], "accepted interval")
    require(0 < row["cfl"] <= 1 and 0 <= row["face_error"] < 1e-10
            and 0 <= row["kick_residual"] < 1e-10, "CFL or transfer")
    require(all(abs(row[k]/old[k]-1) < 1e-10 for k in ("gas_mass", "dm_mass")), "mass balance")
    expansion = (b-a)*(old["layer_energy"]+row["layer_energy"])/2
    change = row["gas_energy"]-old["gas_energy"]
    joint = change + row["dm_kinetic"]-old["dm_kinetic"] + b*row["layer_energy"]-a*old["layer_energy"]
    check([row["expansion_work"], joint-expansion, row["gas_work"], row["face_work"]],
          [expansion, row["energy_defect"], change, change], "energy identity", 1e-11)
    kicks(step, row)


def archived(policy, rule, n, count, data, step):
    """Compare the common prefix and, for full, the entire original first step."""
    key = f"{policy}-{n}-{count}"
    pins = json.loads((OLD / "results.json").read_text())["cases"][key]
    csv_path, record = [OLD / "rows" / f"{key}.{ext}" for ext in ("csv", "visc")]
    require(digest(csv_path) == pins["csv_sha256"] and digest(record) == pins["ledger_sha256"]
            and pins["physical_pass"], "unverified previous viscosity run")
    reference = rows(csv_path, 1)
    require(data[0].keys() == reference[0].keys(), "changed CSV fields")
    common = ["a", "tau", "cfl", "gas_energy", "gas_work", "mass_transport", "face_work",
              "dm_kinetic", "layer_energy", "gas_mass", "dm_mass", "gas_force"]
    common += [f"{k}_{i}" for i in range(n) for k in ("rho", "dm_x", "dm_q")]
    for j, old in enumerate(reference):
        keys = old.keys() if not j or rule == "full" else common
        check([data[j][k] for k in keys], [old[k] for k in keys], f"archived CSV {j}", 1e-10)
    source = Reader(record.read_text())
    check(source.row(f"C2_ENTROPY_VISCOSITY_V1 {policy} {n}", 2),
          (step["STEP"][3], K0), "archived controls")
    for tag, size in (("BEFORE", 5), ("AFTER", 5), ("PLANE", 7), ("RIGHT", 4)):
        for i, previous in enumerate(source.block(tag, n, size)):
            if tag == "BEFORE" or rule == "full":
                actual = step[tag][i][:size]
                if tag == "PLANE":
                    check([actual[4]], [previous[4]], "archived ratio", 1e-10)
                    actual, previous = actual[:4]+actual[5:], previous[:4]+previous[5:]
                check(actual, previous, "archived "+tag)
    source.end(f"END {n}", 2)


def normalized(heat, required, initial):
    excess = heat-required
    return dict(fraction_thermal=heat/initial, excess_heat=excess, excess_fraction=excess/initial,
                heat_over_deficit=heat/required if required else None)


def review(directory, key):
    policy, rule, n, count = CASES[key]
    csv_path, record = [directory / f"{key}.{ext}" for ext in ("csv", "visc")]
    steps = parse(record.read_text(), policy, rule, n, count)
    data = rows(csv_path, len(steps))
    archived(policy, rule, n, count, data, steps[0])
    return review_steps(csv_path, record, rule, n, steps, data)


def review_steps(csv_path, record, rule, n, steps, data, *, verify_bounds=None):
    """Shared ledger reduction after the caller has verified its initial conditions."""
    require(steps and len(data) == len(steps) + 1 and len(steps[0]["START"]) == n,
            "inconsistent records")
    start = steps[0]["START"]
    boundary(start, steps[0]["FIELD0"], data[0])
    require(all(abs(thermal(u)/bound(u[0], n)-1) < 1e-10 for u in start), "initial entropy")
    initial = math.fsum(map(thermal, start))
    intervals = []
    for j, step in enumerate(steps, 1):
        stats = exchange(step, rule, verify_bounds=verify_bounds)
        accounting(data[j-1], data[j], step)
        stats.update(boundary(step["FINAL"], step["FIELD1"], data[j]))
        stats.update(normalized(stats["dissipated"], stats["required_heat"], initial))
        intervals.append(dict(step=j, a=data[j]["a"], cfl=data[j]["cfl"], **stats))
    require(math.fsum(abs(x["gas_work"]-x["face_work"]) for x in data[1:]) < 1e-11,
            "cumulative face work")
    heat = math.fsum(r["dissipated"] for r in intervals)
    required = math.fsum(r["required_heat"] for r in intervals)
    end = intervals[-1]
    report = dict(steps=intervals, a=end["a"], initial_thermal=initial, dissipated=heat,
                  required_heat=required, max_dq=max(r["max_dq"] for r in intervals),
                  minimum_k=end["minimum_k"], central_k=end["central_k"],
                  thermal_ratio=end["thermal_ratio"], min_pressure=end["min_pressure"],
                  physical_pass=all(r["physical_pass"] for r in intervals),
                  csv_sha256=digest(csv_path), ledger_sha256=digest(record),
                  **normalized(heat, required, initial))
    return report, steps[-1]["FINAL"]


def difference(left, right):
    """Right minus left at fixed epoch. Restrict fine gas integrals before primitive recovery."""
    (a, coarse), (b, fine) = left, right
    check([a["a"]], [b["a"]], "comparison epoch")
    n = len(coarse)
    if len(fine) == 2*n:
        fine = [tuple(x+y for x, y in zip(l, r)) for l, r in zip(fine[::2], fine[1::2])]
    require(len(fine) == n, "comparison grids")
    result = {k: b[k]-a[k] for k in ("fraction_thermal", "excess_fraction", "max_dq",
                                     "minimum_k", "central_k", "thermal_ratio")}
    changes = [[abs(x-y) for x, y in zip(primitives(l, n), primitives(r, n))]
               for l, r in zip(coarse, fine)]
    result["profile_max_abs"] = dict(zip(("rho", "q", "pressure", "entropy"),
                                          map(max, zip(*changes))))
    return result


def audit(directory, case=None):
    results = {key: review(directory, key) for key in ([case] if case else CASES)}
    cases = {key: pair[0] for key, pair in results.items()}
    output = dict(accounting_pass=True, physical_pass=all(row["physical_pass"] for row in cases.values()),
                  cases=cases, clock={}, mesh={}, rule={})
    if not case:
        for key, (policy, rule, n, count) in CASES.items():
            for name, enabled, other in (
                    ("clock", count == 384, f"{policy}-{rule}-{n}-192"),
                    ("mesh", n > 8, f"{policy}-{rule}-{n//2}-{count}"),
                    ("rule", rule == "scaled", f"{policy}-full-{n}-{count}")):
                if enabled:
                    output[name][key] = difference(results[other], results[key])
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--case", choices=CASES)
    args = parser.parse_args()
    result = audit(args.directory, args.case)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result["physical_pass"]))
