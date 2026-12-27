#!/usr/bin/env python3
"""Independent audit of smooth material layers with linear nodal velocities."""
import argparse
from collections import namedtuple
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


SIDES = (16, 32, 64)
CLOCKS = (192, 384, 768, 1536)
CASES = {f"n{n}-{clock}": (n, clock) for n in SIDES for clock in CLOCKS}
EPS, GAMMA, A0 = 1/16, 5/3, .25
R = 2.8*EPS
GAS, DM = .16*3/(8*math.pi), .84*3/(8*math.pi)
K0 = .018**2/(GAMMA*GAS**(GAMMA-1))
Gas = namedtuple("Gas", "x q h m rho p entropy internal kinetic phi avg left right")
Point = namedtuple("Point", "x q m phi force")
State = namedtuple("State", "a binding gas_ke dm_ke internal momentum force gas dm")
Load = namedtuple("Load", "pressure left right dm")
Step = namedtuple("Step", "a b before drift after iterations dq quadrature position impulse chain mech expansion")
GAUSS = {
    4: ((.3399810435848563, .6521451548625461), (.8611363115940526, .34785484513745385)),
    8: ((.1834346424956498, .3626837833783620), (.5255324099163290, .3137066458778873),
        (.7966664774136267, .2223810344533745), (.9602898564975363, .1012285362903763)),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def check(values, target, label, tol=1e-14):
    require(len(values) == len(target), label+" shape")
    err = max(abs(x-y) for x, y in zip(values, target))
    require(err <= tol, f"{label} discrepancy {err}")
    return err


def rule(order):
    for node, weight in GAUSS[order]:
        for sign in (-1, 1):
            yield (1+sign*node)/2, weight/2


# For a unit point sheet the periodic Green function is 2π(|x|-x²-1/6).
# For the spline, replace |x| by R H(|x|/R). The shell mass w(t) gives
# H'''=-w(t)/t, H(0)=31/140, H'(0)=0 and H''(0)=14/5.
# Coefficients in increasing powers of t, then (t-1/2)_+.
POLY = ((0., ((0, 31/140), (2, 7/5), (4, -4/3), (6, 8/5), (7, -32/35))),
        (.5, ((6, 16/15), (7, 128/105))))


def kernel(distance):
    """Return potential, acceleration, and two periodic potential primitives."""
    x = math.remainder(distance, 1.)
    r = abs(x)
    if r >= R:
        h, slope = r, 1.
        first = r*r/2 + 3*R**2/80
        second = r**3/6 + 3*R**2*r/80 - 127*R**3/24192
    else:
        h = slope = first = second = 0.
        for shift, terms in POLY:
            t = r/R-shift
            if t < 0:
                continue
            for degree, coeff in terms:
                term = coeff*t**degree
                h += term
                if degree:
                    slope += degree*coeff*t**(degree-1)
                first += term*t/(degree+1)
                second += term*t*t/((degree+1)*(degree+2))
        h, first, second = R*h, R**2*first, R**3*second
    c = 1/6 + 3*R**2/40
    sign = math.copysign(1., x)
    return (math.tau*(h-x*x-c), math.tau*(2*x-sign*slope),
            math.tau*sign*(first-r**3/3-c*r), math.tau*(second-r**4/12-c*x*x/2))


def widths(x):
    return [b-a for a, b in zip(x, x[1:]+[x[0]+1.])]


def field(x, mass, y, dust):
    """Integrate the periodic gas by parts against its density jumps. Include self terms."""
    h = widths(x)
    require(min(h) > 0, "crossed gas faces")
    rho = [m/w for m, w in zip(mass, h)]
    jumps = [r-rho[i-1] for i, r in enumerate(rho)]

    def sample(z):
        layers = [(jump, kernel(z-u)) for u, jump in zip(x, jumps)]
        points = [(m, kernel(z-u)) for u, m in zip(y, dust)]
        phi = math.fsum([j*k[2] for j, k in layers]+[m*k[0] for m, k in points])
        primitive = math.fsum([j*k[3] for j, k in layers]+[m*k[2] for m, k in points])
        g = math.fsum([-j*k[0] for j, k in layers]+[m*k[1] for m, k in points])
        return phi, primitive, g

    edges = [sample(z) for z in x]
    gas, dm = [], []
    for i, (phi, primitive, _) in enumerate(edges):
        right, other, _ = edges[(i+1) % len(x)]
        mean = (other-primitive)/h[i]
        gas.append((phi, mean, rho[i]*(phi-mean), rho[i]*(mean-right)))
    for z, m in zip(y, dust):
        phi, _, g = sample(z)
        dm.append((phi, m*g))
    return gas, dm


def path(start, end, order):
    """Integrate each unassembled force load along the measured segment."""
    samples = []
    for t, weight in rule(order):
        def positions(first, last):
            return [u.x + t*(v.x-u.x) for u, v in zip(first, last)]
        gas, dm = field(positions(start.gas, end.gas), [u.m for u in start.gas],
                        positions(start.dm, end.dm), [u.m for u in start.dm])
        samples.append([weight*f for cell, particle in zip(gas, dm)
                        for f in (*cell[2:], particle[1])])
    return list(map(math.fsum, zip(*samples)))


def shift(u):
    return 0. if u in (0., .5, 1.) else .625*math.sin(math.tau*u)/math.tau


def label(x):
    lo, hi = 0., 1.
    for _ in range(60):
        mid = (lo+hi)/2
        if mid+shift(mid) < x:
            lo = mid
        else:
            hi = mid
    return x if x in (0., .5, 1.) else (lo+hi)/2


def initial(rows, state):
    n = len(rows)
    edges = [label(i/n) for i in range(n+1)]
    old_ke, new_ke, changes = [], [], []
    for i, ((lo, hi), cell, particle) in enumerate(zip(zip(edges, edges[1:]), state.gas, state.dm)):
        m = GAS*(hi-lo)
        # Integrate the old cell mean independently in the uniform mass label.
        q = math.fsum(w*shift(lo+t*(hi-lo))/2 for t, w in rule(8))
        l, r = shift(lo)/2, shift(hi)/2
        mean = (l+r)/2
        old_ke.append(m*q*q/2)
        new_ke.append(m*(l*l+l*r+r*r)/6)
        changes.append(mean-q)
        check(rows[i][:4], (lo, hi, q, mean), "initial labels or velocity", 1e-10)
        check(rows[i][4:], (old_ke[-1], new_ke[-1]), "initial kinetic energy")
        check((cell.m, particle.m), (m, DM/n), "initial masses")
        check((cell.x, cell.q, particle.x, particle.q),
              (i/n, l, i/n+shift(i/n), shift(i/n)/2), "initial positions or velocities", 1e-10)
        check((cell.entropy/K0,), (1.,), "initial entropy", 1e-10)
    old, new = math.fsum(old_ke), math.fsum(new_ke)
    return dict(old_kinetic=old, linear_kinetic=new, kinetic_change=new-old,
                change_over_initial_thermal=(new-old)/state.internal,
                max_abs_mean_q_change=max(map(abs, changes)), signed_mean_q_changes=changes)


def pressure_star(u, v):
    ratio = (v.h-u.h)/u.h
    if not ratio:
        return (GAMMA-1)*u.internal/u.h
    return -u.internal*math.expm1((1-GAMMA)*math.log1p(ratio))/(v.h-u.h)


def boundary(state, start):
    gas, dm = state.gas, state.dm
    n = len(gas)
    x, y = [u.x for u in gas], [p.x for p in dm]
    h = widths(x)
    m, dust = [u.m for u in gas], [p.m for p in dm]
    require(min(h+dust+m+widths(y)) > 0, "invalid masses or layer order")
    require(m == [u.m for u in start.gas] and dust == [p.m for p in start.dm], "changed material mass")
    check((math.fsum(m), math.fsum(dust)), (GAS, DM), "mass inventory")
    fg, fd = field(x, m, y, dust)
    kinetic, internal, momentum, entropy, bound = [], [], [], [], []
    field_error = 0.
    for i, (u, p) in enumerate(zip(gas, dm)):
        j = (i+1) % n
        require(min(u.h, u.rho, u.p, u.internal, u.entropy) > 0, "nonpositive gas")
        rho = u.m/h[i]
        heat = u.p*h[i]/(GAMMA-1)
        kinetic.append(u.m*(u.q*u.q+u.q*gas[j].q+gas[j].q**2)/6)
        internal.append(heat)
        momentum.append(u.m*(u.q+gas[j].q)/2 + p.m*p.q)
        entropy.append(u.p/(K0*rho**GAMMA))
        bound.append(K0*rho**GAMMA*h[i]/(GAMMA-1))
        check((u.h, u.internal, u.kinetic), (h[i], heat, kinetic[-1]), "gas integrals")
        check((u.rho, u.entropy/K0), (rho, entropy[-1]), "density and entropy", 1e-10)
        field_error = max(field_error, check(u[9:], fg[i], "gas field", 1e-10),
                          check(p[3:], fd[i], "particle field", 1e-10))
        other = gas[-1-i]
        check((u.m/other.m, u.h/other.h, u.p/other.p, u.q+gas[-i].q,
               p.q+dm[-i].q, math.remainder(u.x+gas[-i].x, 1.), math.remainder(p.x+dm[-i].x, 1.)),
              (1., 1., 1., 0., 0., 0., 0.), "reflection", 1e-10)
    binding = math.fsum(u.m*f[1]+p.m*g[0] for u, p, f, g in zip(gas, dm, fg, fd))/2
    force = math.fsum(a[2]+a[3]+b[1] for a, b in zip(fg, fd))
    measured = math.fsum(u.m*u.avg+p.m*p.phi for u, p in zip(gas, dm))/2
    resultant = math.fsum(u.left+u.right+p.force for u, p in zip(gas, dm))
    check((state.binding, state.force), (measured, resultant), "reported potential and force sums")
    totals = (binding, math.fsum(kinetic), math.fsum(p.m*p.q*p.q for p in dm)/2,
              math.fsum(internal), math.fsum(momentum), force)
    check(state[1:7], totals, "state totals", 1e-11)
    check(state[2:6], totals[1:5], "measured kinetic, thermal and momentum")
    require(max(map(abs, (*totals[-2:], state.momentum, state.force))) <= 1e-10, "net balance")
    ratio = totals[3]/math.fsum(bound)
    return dict(a=state.a, gas_mass=math.fsum(m), dm_mass=math.fsum(dust),
                binding=binding, gas_ke=totals[1], dm_ke=totals[2], internal=totals[3],
                momentum=totals[4], net_force=force, max_field_error=field_error, thermal_ratio=ratio,
                min_k=min(entropy), central_k=math.fsum(entropy[n//2-1:n//2+1])/2,
                min_pressure=min(u.p for u in gas), min_width=min(h),
                physical_pass=min(ratio, min(entropy)) >= 1-1e-10)


def factors(j, clock):
    a, b = [A0*2.5**(i/clock) for i in (j-1, j)]
    mid = (a*b)**.25
    return (a, b, 2*(mid-math.sqrt(a)), 2*(1/math.sqrt(a)-1/math.sqrt(b)), 2*(math.sqrt(b)-mid))


def advance(old, new, left, right, step, loads):
    """Use the consistent linear-element mass matrix and the measured drift path."""
    check((old.a, new.a), (step.a, step.b), "step endpoints")
    require(step.iterations.is_integer() and 1 <= step.iterations <= 32 and 0 <= step.dq <= 5e-13,
            "reported iteration bound")
    n = len(old.gas)
    d, k = step.drift, step.before+step.after
    check((k/d,), (math.sqrt(step.a*step.b),), "effective scale factor", 1e-10)
    fine, coarse = path(old, new, 8), path(old, new, 4)
    quad = check(fine, coarse, "path quadrature", 1e-11)
    force_error = check([f for load in loads for f in load[1:]], fine, "gravity loads", 1e-11)
    pressure = [pressure_star(u, v) for u, v in zip(old.gas, new.gas)]
    require(min(pressure) > 0 and min(l.pressure for l in loads) > 0, "nonpositive pressure load")
    check([l.pressure for l in loads], pressure, "pressure loads", 1e-10)
    dq = [v.q-u.q for u, v in zip(old.gas, new.gas)]
    drifts, impulses, thermal, works, pressure_work = [], [], [], [], []
    for i, (u, v, p, q) in enumerate(zip(old.gas, new.gas, old.dm, new.dm)):
        j = (i+1) % n
        dx, dy = v.x-u.x, q.x-p.x
        drifts.extend((dx-d*(u.q+v.q)/2, dy-d*(p.q+q.q)/2))
        inertia = (old.gas[i-1].m*(dq[i-1]+2*dq[i])+u.m*(2*dq[i]+dq[j]))/6
        gravity = fine[3*i]+fine[3*(i-1)+1]
        particle = fine[3*i+2]
        stress = pressure[i-1]-pressure[i]
        impulses.extend((inertia-k*gravity-d*stress, p.m*(q.q-p.q)-k*particle))
        thermal.append((v.internal-u.internal)+pressure[i]*(v.h-u.h))
        works.extend((gravity*dx, particle*dy))
        pressure_work.append(stress*dx)
    change = right["binding"]-left["binding"]
    kinetic = math.fsum(right[j]-left[j] for j in ("gas_ke", "dm_ke"))
    internal = right["internal"]-left["internal"]
    gravity_work = math.fsum(works)
    chain = change+gravity_work
    mech = kinetic+internal+k/d*change
    expansion = kinetic+internal+(old.a+new.a)/2*change
    expected = ((old.a+new.a)/2-k/d)*change
    check((expansion, step.expansion), (expected, expected), "expansion work", 1e-11)
    position, impulse, heat = [max(map(abs, a)) for a in (drifts, impulses, thermal)]
    require(0 <= step.quadrature <= 1e-11 and 0 <= step.position <= 1e-11
            and 0 <= step.impulse <= 1e-11 and max(position, impulse) <= 1e-11, "update bounds")
    stress_work = math.fsum(pressure_work)
    require(heat <= 1e-14 and abs(internal+stress_work) <= 1e-11, "pressure work closure")
    require(max(map(abs, (chain, mech, step.chain, step.mech))) <= 1e-11, "mechanical identity")
    check(step[7:], (quad, position, impulse, chain, mech, expansion), "step diagnostics", 1e-11)
    return dict(a=new.a, iterations=int(step.iterations), reported_last_dq=step.dq,
                quadrature_max=quad, reported_quadrature_max=step.quadrature, max_load_error=force_error,
                drift_max=position, impulse_max=impulse, internal_work_max=heat,
                pressure_work=stress_work, pressure_residual=internal+stress_work,
                gravity_work=k/d*gravity_work,
                binding_change=change, kinetic_change=kinetic, internal_change=internal,
                work_chain=chain, mech_residual=mech, expansion_residual=expansion,
                expansion_prediction=expected, expansion_mismatch=expansion-expected)


class Reader:
    def __init__(self, text):
        self.lines = iter(text.splitlines())

    def row(self, prefix, count):
        parts = next(self.lines, "").split()
        tags = prefix.split()
        require(parts[:len(tags)] == tags and len(parts) == len(tags)+count, "expected "+prefix)
        values = tuple(map(float, parts[len(tags):]))
        require(all(map(math.isfinite, values)), "nonfinite "+prefix)
        return values

    def state(self, j, n):
        head = self.row(f"STATE {j}", 7)
        gas = [Gas(*self.row(f"GAS {i}", 13)) for i in range(n)]
        dm = [Point(*self.row(f"DM {i}", 5)) for i in range(n)]
        return State(*head, gas, dm)


def read(text, n, clock):
    require(n in SIDES and clock in CLOCKS, "unsupported case")
    stream = Reader(text)
    count = clock//192
    check(stream.row(f"MATERIAL_V1 {n} {clock} {count}", 3), (EPS, GAMMA, K0), "model")
    rows = [stream.row(f"INITIAL {i}", 6) for i in range(n)]
    start = old = stream.state(0, n)
    check((start.a,), (A0,), "initial epoch")
    boundaries, steps = [boundary(start, start)], []
    seed = initial(rows, start)
    for j in range(1, count+1):
        info = Step(*stream.row(f"STEP {j}", 13))
        check(info[:5], factors(j, clock), "Einstein-de Sitter integrals")
        loads = [Load(*stream.row(f"LOAD {i}", 4)) for i in range(n)]
        new = stream.state(j, n)
        boundaries.append(boundary(new, start))
        steps.append(advance(old, new, boundaries[-2], boundaries[-1], info, loads))
        old = new
    stream.row(f"END {count}", 0)
    require(next(stream.lines, None) is None, "trailing material rows")
    report = dict(initial=seed, states=boundaries, steps=steps,
                  min_k=min(s["min_k"] for s in boundaries),
                  min_pressure=min(s["min_pressure"] for s in boundaries),
                  cumulative_expansion_residual=math.fsum(r["expansion_residual"] for r in steps),
                  cumulative_mech_residual=math.fsum(r["mech_residual"] for r in steps),
                  physical_pass=all(s["physical_pass"] for s in boundaries))
    return report, old


def difference(first, second):
    """Compare matched material faces. Restrict masses and widths before taking density."""
    (a, coarse), (b, fine) = first, second
    n = len(coarse.gas)
    ratio = len(fine.gas)//n
    require(ratio in (1, 2) and len(fine.gas) == n*ratio, "unmatched grids")
    check((coarse.a,), (fine.a,), "common epoch")
    differences = []
    for i, (u, p) in enumerate(zip(coarse.gas, coarse.dm)):
        cells = fine.gas[ratio*i:ratio*(i+1)]
        v, q = cells[0], fine.dm[ratio*i]
        m = math.fsum(c.m for c in cells)
        check((u.m,), (m,), "restricted mass")
        width = math.fsum(c.h for c in cells)
        velocity = math.fsum(c.m*(c.q+fine.gas[(ratio*i+j+1) % len(fine.gas)].q)/2
                             for j, c in enumerate(cells))/m
        heat = math.fsum(c.internal for c in cells)
        differences.append((v.x-u.x, v.q-u.q, q.x-p.x, q.q-p.q, m/width-u.rho,
                            velocity-(u.q+coarse.gas[(i+1) % n].q)/2,
                            (GAMMA-1)*heat/width-u.p, heat-u.internal,
                            math.fsum(c.kinetic for c in cells)-u.kinetic))
    names = ("gas_x", "gas_q", "dm_x", "dm_q", "rho", "mean_q", "mean_pressure", "internal", "kinetic")
    result = {k: b["states"][-1][k]-a["states"][-1][k] for k in
              ("binding", "gas_ke", "dm_ke", "internal", "central_k", "min_k", "thermal_ratio")}
    result["expansion_residual"] = b["cumulative_expansion_residual"]-a["cumulative_expansion_residual"]
    result["profile_max_abs"] = {name: max(map(abs, column)) for name, column in zip(names, zip(*differences))}
    return result


def verified(body, job, binary, n, clock):
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == ["./solver", "material", str(n), str(clock)]
            and job["threads"] == job["cpu"] == 1 and job["memory"] == "2Gi"
            and job["inputs"] == {"solver": binary} and job["return_code"] == 0
            and lfs in (0, 1) and sha256(body).hexdigest() == job["archived_sha256"]
            and sha256(body+b"\n"*lfs).hexdigest() == job["output_sha256"], "case receipt")
    return body.decode("ascii")


def decreases(changes):
    """Strict decrease of each successive absolute difference. No convergence gate."""
    def trend(series):
        return [abs(b) < abs(a) for a, b in zip(series, series[1:])]

    result = {k: trend([v[k] for v in changes]) for k in changes[0] if k != "profile_max_abs"}
    result["profile_max_abs"] = {k: trend([v["profile_max_abs"][k] for v in changes])
                                  for k in changes[0]["profile_max_abs"]}
    return result


def review(directory):
    meta = json.loads((directory / "provenance.json").read_bytes())
    binary, jobs = meta["binaries"]["sheet-force"], meta["runs"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]), "build")
    names = {k for k, job in jobs.items() if re.match(r"n\d+-", k) or job["args"][:2] == ["./solver", "material"]}
    files = {f.stem for f in directory.glob("n[0-9]*-*.txt")}
    require(names == CASES.keys() == files, "material inventory")
    records, clock_changes, grid_changes = {}, {}, {}
    for key, (n, clock) in CASES.items():
        raw = (directory / (key+".txt")).read_bytes()
        records[key] = read(verified(raw, jobs[key], binary, n, clock), n, clock)
        if clock > CLOCKS[0]:
            clock_changes[key] = difference(records[f"n{n}-{clock//2}"], records[key])
        if n > SIDES[0]:
            grid_changes[key] = difference(records[f"n{n//2}-{clock}"], records[key])
    cases = {k: pair[0] for k, pair in records.items()}
    physical = all(row["physical_pass"] for row in cases.values())
    clock_trend = {n: decreases([clock_changes[f"n{n}-{t}"] for t in CLOCKS[1:]]) for n in SIDES}
    grid_trend = {t: decreases([grid_changes[f"n{n}-{t}"] for n in SIDES[1:]]) for t in CLOCKS}
    return dict(cases=cases, clock_changes=clock_changes, grid_changes=grid_changes,
                clock_differences_decrease=clock_trend, grid_differences_decrease=grid_trend,
                binary=binary, revision=meta["revision"], accounting_pass=True,
                physical_pass=physical, passed=physical)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    report = review(parser.parse_args().rows)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
