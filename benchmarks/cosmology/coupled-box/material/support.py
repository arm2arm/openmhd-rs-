#!/usr/bin/env python3
"""Post hoc localization of the material density exception on archived faces."""
import argparse
from collections import namedtuple
from hashlib import sha256
import json
import math
from pathlib import Path

import material as m
from material import check, require


PINS = {
    "material.py": "f75d8be669ea529dca8a99b6c43dfd016fe1c17898cb21c48bf7e742a0fa68ee",
    "results.json": "025ee187b4ef964558dd03b81720946c55e1e9eaec897a9fe8827ba7c0197ddb",
    "rows/provenance.json": "2b289797c1357df2d74b23345d07ea1fc056bf5d314d1c16decfc1289d91c38e",
}
History = namedtuple("History", "labels gas steps impulses pressure_error")
Interval = namedtuple("Interval", "mass width jump")
Impulse = namedtuple("Impulse", "measured gravity pressure")


def project(mass, gravity, pressure):
    """Apply the inverse periodic linear-element inertia to two measured loads."""
    n = len(mass)
    require(n >= 3 and min(mass) > 0 and len(gravity) == len(pressure) == n, "load inventory")
    # Eliminate both right-hand sides together, independently of the driver's Cholesky.
    rows = [[0.]*n+[g, p] for g, p in zip(gravity, pressure)]
    for i, value in enumerate(mass):
        j = (i+1) % n
        for a, b in ((i, j), (j, i)):
            rows[a][a] += value/3
            rows[a][b] += value/6
    for i, row in enumerate(rows):
        pivot = row[i]
        require(pivot > 0, "singular inertia")
        for k in range(i, n+2):
            row[k] /= pivot
        for j, other in enumerate(rows):
            if j != i and other[i]:
                factor = other[i]
                for k in range(i, n+2):
                    other[k] -= factor*row[k]
    return [row[-2] for row in rows], [row[-1] for row in rows]


def pressure_acceleration(u):
    """Initial smooth gas only. With J = dx/du, −P_x/ρ = c₀² J'/J^(γ+1)."""
    jac = 1+.625*math.cos(math.tau*u)
    slope = 0. if u in (0., .5, 1.) else -.625*math.tau*math.sin(math.tau*u)
    return .018**2*slope/jac**(m.GAMMA+1)


def history(text, n, clock):
    # m.review has already checked the complete archive, including gravity
    # quadrature and these impulses. Retain all gas faces for the decomposition.
    stream = m.Reader(text)
    count = clock//192
    check(stream.row(f"MATERIAL_V1 {n} {clock} {count}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [stream.row(f"INITIAL {i}", 6)[0] for i in range(n)]
    gas = [stream.state(0, n).gas]
    mass = [u.m for u in gas[0]]
    stress = [gas[0][i-1].p-u.p for i, u in enumerate(gas[0])]
    _, acceleration = project(mass, [0.]*n, stress)
    error = [x-pressure_acceleration(u) for x, u in zip(acceleration, labels)]
    steps, impulses = [], []
    for j in range(1, count+1):
        step = m.Step(*stream.row(f"STEP {j}", 13))
        loads = [m.Load(*stream.row(f"LOAD {i}", 4)) for i in range(n)]
        gas.append(stream.state(j, n).gas)
        steps.append(step)
        kick = step.before+step.after
        gravity = [kick*(loads[i-1].right+l.left) for i, l in enumerate(loads)]
        pressure = [step.drift*(loads[i-1].pressure-l.pressure) for i, l in enumerate(loads)]
        g, p = project(mass, gravity, pressure)
        measured = [v.q-u.q for u, v in zip(gas[-2], gas[-1])]
        impulses.append(Impulse(measured, g, p))
    stream.row(f"END {count}", 0)
    require(next(stream.lines, None) is None, "trailing rows")
    residual = max(abs(q-g-p) for step in impulses for q, g, p in zip(*step))
    require(residual <= 1e-10, "velocity decomposition")
    return History(labels, gas, steps, impulses, error), residual


def weights(drifts):
    """A velocity increment acts on half its own drift and every later drift."""
    require(drifts and all(d > 0 and math.isfinite(d) for d in drifts), "drift sequence")
    return [d/2+math.fsum(drifts[j+1:]) for j, d in enumerate(drifts)]


def restrict(cells, support, i):
    """An interval is defined by two matched outer faces, including across the seam."""
    n = len(cells)
    require(0 <= i < support and n % support == 0, "unmatched support")
    first, end = i*(n//support), (i+1)*(n//support)
    left, right = cells[first], cells[end % n]
    width = right.x+(end == n)-left.x
    local = cells[first:end]
    mass = math.fsum(u.m for u in local)
    require(width > 0 and mass > 0, "nonpositive interval")
    check((width,), (math.fsum(u.h for u in local),), "restricted width")
    return Interval(mass, width, right.q-left.q)


def density_split(coarse, fine):
    """Exact fine minus coarse identity, keeping even the mass rounding term."""
    dm = (fine.mass-coarse.mass)/fine.width
    dh = -coarse.mass*(fine.width-coarse.width)/(coarse.width*fine.width)
    rho = fine.mass/fine.width-coarse.mass/coarse.width
    check((rho,), (dm+dh,), "density identity")
    return dict(rho=rho, rho_mass=dm, rho_width=dh, rho_relative=rho/(coarse.mass/coarse.width))


def layer(old, new, support, i):
    """Difference the velocity jumps on common faces, then integrate them in time."""
    drifts = [s.drift for s in old.steps]
    seq = [[restrict(cells, support, i) for cells in h.gas] for h in (old, new)]
    a, b = seq
    left, right = i/support, (i+1)/support
    indices = [(i*len(h.labels)//support, (i+1)*len(h.labels)//support) for h in (old, new)]
    labels, errors = [], []
    for h, (l, r), local in zip((old, new), indices, seq):
        labels.append([h.labels[l], h.labels[r] if r < len(h.labels) else 1.])
        errors.append([h.pressure_error[l], h.pressure_error[r % len(h.labels)]])
        # x = u + s(u) and q = sqrt(a₀) s(u) at the initial faces.
        lo, hi = labels[-1]
        check((local[0].mass,), (m.GAS*(hi-lo),), "label mass")
        check((local[0].width, local[0].jump), (right-left, math.sqrt(m.A0)*(right-left-hi+lo)),
              "analytic initial displacement", 1e-10)
    check(*labels, "matched labels")
    for x, y in zip(a, b):
        check((x.mass, y.mass), (a[0].mass, a[0].mass), "matched material")
    diff = [y.width-x.width for x, y in zip(a, b)]
    velocity = [y.jump-x.jump for x, y in zip(a, b)]
    ballistic = math.fsum(drifts)*velocity[0]
    intervals = []
    for j, (d, w) in enumerate(zip(drifts, weights(drifts))):
        def jumps(h, ix):
            l, r = ix
            return [q[r % len(q)]-q[l] for q in h.impulses[j]]
        u, v = jumps(old, indices[0]), jumps(new, indices[1])
        measured, gravity, pressure = [w*(y-x) for x, y in zip(u, v)]
        drift = d*(velocity[j]+velocity[j+1])/2
        check((diff[j+1]-diff[j], measured), (drift, gravity+pressure), "interval width", 1e-11)
        intervals.append(dict(step=j+1, drift_width=drift, cumulative_width=diff[j+1],
                              acceleration=measured, gravity=gravity, pressure=pressure))
    total = {k: math.fsum(row[k] for row in intervals) for k in ("acceleration", "gravity", "pressure")}
    closure = diff[-1]-diff[0]-ballistic-total["acceleration"]
    load_closure = total["acceleration"]-total["gravity"]-total["pressure"]
    check((closure, load_closure), (0., 0.), "integrated width", 1e-11)
    return dict(i=i, initial_x=[left, right], labels=labels[0], initial_width=diff[0],
                initial_velocity_jump=velocity[0], initial_density=density_split(a[0], b[0])["rho"],
                initial_pressure_acceleration_errors=errors,
                coarse_mass=a[-1].mass, fine_mass=b[-1].mass,
                coarse_width=a[-1].width, fine_width=b[-1].width,
                coarse_density=a[-1].mass/a[-1].width, fine_density=b[-1].mass/b[-1].width,
                width=diff[-1], ballistic=ballistic, intervals=intervals,
                width_closure=closure, load_closure=load_closure,
                **total, **density_split(a[-1], b[-1]))


def extrema(values):
    """Report the actual extremizer and its reflection, with no numerical tie rule."""
    def pair(i):
        j = len(values)-1-i
        return dict(i=i, value=values[i], mirror=j, mirror_value=values[j])
    ids = range(len(values))
    return dict(minimum=pair(min(ids, key=values.__getitem__)),
                maximum=pair(max(ids, key=values.__getitem__)),
                absolute=pair(max(ids, key=lambda i: abs(values[i]))))


def comparison(old, new, support):
    require([s[:5] for s in old.steps] == [s[:5] for s in new.steps], "unmatched clocks")
    rows = [layer(old, new, support, i) for i in range(support)]
    rho = [r["rho"] for r in rows]

    def norms(w):
        scale = math.fsum(w)
        return dict(mean_abs=math.fsum(x*abs(y) for x, y in zip(w, rho))/scale,
                    rms=math.sqrt(math.fsum(x*y*y for x, y in zip(w, rho))/scale))

    peaks = {key: extrema([r[key] for r in rows]) for key in
             ("rho", "rho_relative", "width", "gravity", "pressure")}
    checks = {key: max(abs(r[key]) for r in rows) for key in
              ("initial_width", "initial_velocity_jump", "initial_density",
               "ballistic", "width_closure", "load_closure")}
    checks["mass"] = max(abs(r["fine_mass"]-r["coarse_mass"]) for r in rows)
    return dict(support=support, coarse=len(old.labels), fine=len(new.labels), extrema=peaks,
                max_abs=checks, density_max_abs=max(map(abs, rho)), layers=rows,
                equal_intervals=norms([1.]*support), volume=norms([r["coarse_width"] for r in rows]),
                material=norms([r["coarse_mass"] for r in rows]))


def review(directory):
    root = Path(__file__).resolve().parent
    inputs = {}
    for key, pin in PINS.items():
        path = directory/"provenance.json" if key.startswith("rows/") else root/key
        data = path.read_bytes()
        require(sha256(data).hexdigest() == pin, "changed input "+key)
        inputs[key] = data
    frozen = json.loads(inputs["results.json"])
    jobs = json.loads(inputs["rows/provenance.json"])["runs"]
    replay = m.review(directory)
    for k in ("binary", "revision", "accounting_pass", "physical_pass", "passed"):
        require(replay[k] == frozen[k], "original material result "+k)
    histories, streams, clocks = {}, {}, {}
    for key, (n, clock) in m.CASES.items():
        raw = (directory/(key+".txt")).read_bytes()
        job = jobs[key]
        text = m.verified(raw, job, replay["binary"], n, clock)
        h, error = history(text, n, clock)
        histories[n, clock] = h
        streams[key] = dict(archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"],
                            intervals=len(h.steps), max_abs_velocity_split_error=error)
    for c in m.CLOCKS:
        groups = {}
        for n, support in ((16, 16), (32, 32), (32, 16)):
            key = f"{n}-{2*n}" + ("" if support == n else "-on-16")
            groups[key] = comparison(histories[n, c], histories[2*n, c], support)
            if n == support:
                pair = f"n{2*n}-{c}"
                original = frozen["grid_changes"][pair]["profile_max_abs"]["rho"]
                measured = replay["grid_changes"][pair]["profile_max_abs"]["rho"]
                check((groups[key]["density_max_abs"], measured), (original, original), "original density")
        native = groups["32-64"]["density_max_abs"] < groups["16-32"]["density_max_abs"]
        prior = frozen["grid_differences_decrease"][str(c)]["profile_max_abs"]["rho"]
        require(prior == [native] == [False], "lost native density exception")
        groups["original_density_decreases"] = native
        groups["fixed_density_decreases"] = groups["32-64-on-16"]["density_max_abs"] < groups["16-32"]["density_max_abs"]
        clocks[c] = groups
    return dict(original_sha256=PINS, binary=replay["binary"], revision=replay["revision"],
                original_accounting_pass=replay["accounting_pass"], original_physical_pass=replay["physical_pass"],
                streams=streams, clocks=clocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
