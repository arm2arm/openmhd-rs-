#!/usr/bin/env python3
"""Frozen-rate comparison of three gravity operators on moving product cells."""
import argparse
import cmath
from hashlib import sha256
import itertools
import json
from math import fsum, isfinite, log, log1p, pi, prod, sin, sqrt, tau, exp
from pathlib import Path
import sys

N, AXES, STRIDE = 27, range(3), (1, 3, 9)
COMPONENTS = ("gg", "gp", "pp")
ZERO = (0., 0., 0.)
TOL, FD_TOL, H = 1e-12, 2e-11, 2**-10
MANIFEST = "d1a67fb17926e6891c53d91b5594c134df44f8f4b372af6b086a91d920e079d0"
READER = "bf3921cbad53b92a9d49982e267bb555347e5c327f96f2b0727ed83aee59d794"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def close(x, y, label, tol=TOL):
    error = abs(x-y)
    require(error <= tol, f"{label}: {x} vs {y}")
    return error


def dot(x, y):
    return fsum(a*b for a, b in zip(x, y))


def add(x, y, t=1.):
    return tuple(a+t*b for a, b in zip(x, y))


def zeros(n):
    return [[0., 0., 0.] for _ in range(n)]


def logmean(x, y):
    require(min(x, y) > 0 and isfinite(x+y), "nonpositive density")
    lo, hi = sorted((x, y))
    return lo if x == y else (hi-lo)/log1p((hi-lo)/lo)


def slot(i, d):
    return i//STRIDE[d] % 3


class Grid:
    """Periodic plane coordinates can be unwrapped, including in virtual shifts."""

    def __init__(self, planes, masses, points, point_mass):
        require(len(planes) == 3 and all(len(p) == 3 for p in planes), "plane count")
        require(len(masses) == N and len(points) == len(point_mass) > 0, "body count")
        require(all(len(p) == 3 and all(map(isfinite, p)) for p in points), "point")
        self.planes, self.points = planes, points
        self.mass = tuple(masses) + tuple(point_mass)
        require(all(isfinite(m) and m > 0 for m in self.mass), "body mass")
        centers, widths = [], []
        for p in planes:
            require(p[0] < p[1] < p[2] < p[0]+1, "plane order")
            ends = [(p[j-1]+p[j]-(j == 0))/2 for j in AXES]
            ends.append(ends[0]+1)
            centers.append([(x+y)/2 for x, y in zip(ends, ends[1:])])
            widths.append([y-x for x, y in zip(ends, ends[1:])])

        def cells(data):
            return [tuple(data[d][slot(i, d)] for d in AXES) for i in range(N)]

        self.c, self.w = cells(centers), cells(widths)
        self.v = list(map(prod, self.w))
        close(fsum(self.v), 1., "periodic volume")
        self.rho = [m/v for m, v in zip(masses, self.v)]
        self.groups = [[[(i, self.v[i]/widths[d][j]) for i in range(N) if slot(i, d) == j]
                        for j in AXES] for d in AXES]
        self.faces = []
        for i in range(N):
            for d in AXES:
                j = i + STRIDE[d]*(-2 if slot(i, d) == 2 else 1)
                self.faces.append((i, j, d, self.v[i]/self.w[i][d]))

    def flow(self, q):
        require(len(q) == len(self.mass) and all(
            len(v) == 3 and all(map(isfinite, v)) for v in q), "velocity")
        speed = [[fsum(w*q[i][d] for i, w in group)
                  for group in self.groups[d]] for d in AXES]
        dm, rates = [0.]*N, []
        for i, j, d, area in self.faces:
            s = (speed[d][slot(i, d)]+speed[d][slot(j, d)])/2
            flux = area*logmean(self.rho[i], self.rho[j])*((q[i][d]+q[j][d])/2-s)
            dm[i] -= flux
            dm[j] += flux
            rates.append((s, flux))
        close(fsum(dm), 0., "internal mass transport")
        return speed, dm, rates

    def shifted(self, q, flow, t):
        speed, dm, _ = flow
        return Grid([add(p, s, t) for p, s in zip(self.planes, speed)],
                    add(self.mass[:N], dm, t),
                    [add(x, v, t) for x, v in zip(self.points, q[N:])], self.mass[N:])


def kernel(mode):
    """One member of a ± pair, including its partner's coefficient."""
    k = tuple(tau*u for u in mode)
    k2 = dot(k, k)
    return k, -8*pi*exp(-k2*(1.5/30)**2)/k2


def factors(boxes, order):
    def one(j, x, width):
        z = pi*j*width
        return cmath.exp(1j*tau*j*x)*(sin(z)/z if z else 1.)

    harmonics = range(-order, order+1)
    return [{j: [one(j, c[d], w[d]) for c, w in boxes] for j in harmonics}
            for d in AXES]


def spectral(g, order, energy_only=False):
    """Independent fixed-shape gradient, scalar potential and lab reaction."""
    require(isinstance(order, int) and order > 0, "Fourier order")
    size = len(g.mass)
    boxes = list(zip(g.c, g.w)) + [(p, ZERO) for p in g.points]
    charges = zeros(N)
    if not energy_only:
        for i, j, d, area in g.faces:
            c, w = list(g.c[i]), list(g.w[i])
            c[d] += w[d]/2
            w[d] = 0.
            boxes.append((c, w))
            x = area*(g.rho[i]+g.rho[j])/2
            charges[i][d] -= x
            charges[j][d] += x
    table = factors(boxes, order)
    diagonal = fsum(m*m for m in g.mass[N:])
    energies = {key: [] for key in COMPONENTS}
    physical = {key: zeros(size) for key in COMPONENTS}
    potentials = {key: [0.]*len(boxes) for key in ("gg", "gp")}
    reaction = zeros(size-N)
    for mode in itertools.product(range(-order, order+1), repeat=3):
        if mode <= (0, 0, 0):
            continue
        k, coeff = kernel(mode)
        w = [x*y*z for x, y, z in zip(*(table[d][mode[d]] for d in AXES))]
        gas = sum(m*b for m, b in zip(g.mass[:N], w))
        dm = sum(m*b for m, b in zip(g.mass[N:], w[N:size]))
        cg, cp = coeff*gas.conjugate(), coeff*dm.conjugate()
        energies["gg"].append((cg*gas).real/2)
        energies["gp"].append((cp*gas).real)
        energies["pp"].append(((cp*dm).real-coeff*diagonal)/2)
        if energy_only:
            continue
        for key, field in (("gg", cg), ("gp", cp)):
            phi = potentials[key]
            for i, weight in enumerate(w):
                phi[i] += (weight*field).real
        for i, m in enumerate(g.mass):
            for key, field in ((("gg", cg), ("gp", cp)) if i < N
                               else (("gp", cg), ("pp", cp))):
                amplitude = m*(w[i]*field).imag
                for d in AXES:
                    physical[key][i][d] += amplitude*k[d]
        for d in AXES:
            src = coeff*sum(c[d]*b for c, b in zip(charges, w)).conjugate()
            for r, m, b in zip(reaction, g.mass[N:], w[N:size]):
                r[d] += m*(src*b).real

    energy = {key: fsum(values) for key, values in energies.items()}
    if energy_only:
        return energy
    return energy, physical, potentials, reaction


def scatter(g, phi, lab=False):
    """Transpose the relative flux and the velocity dependence of both planes."""
    out, plane = zeros(N), zeros(3)
    for index, (i, j, d, area) in enumerate(g.faces):
        drop = phi[j]-phi[i]
        if lab:
            for body in (i, j):
                out[body][d] -= 0.5*area*g.rho[body]*drop
            continue
        trace = phi[len(g.mass)+index]
        b = g.rho[i]*(trace-phi[i])-g.rho[j]*(trace-phi[j])
        transport = logmean(g.rho[i], g.rho[j])*drop
        for body in (i, j):
            out[body][d] -= 0.5*area*transport
            plane[d][slot(body, d)] -= 0.5*area*(b-transport)
    for d in AXES:
        for j, entries in enumerate(g.groups[d]):
            for i, weight in entries:
                out[i][d] += weight*plane[d][j]
    return out


def operators(g, physical, potentials, reaction):
    lab, moving = dict(physical), dict(physical)
    lab["gp"] = scatter(g, potentials["gp"], True)+reaction
    for key in ("gg", "gp"):
        moving[key] = scatter(g, potentials[key])+physical[key][N:]
    return {"physical": physical, "laboratory": lab, "moving": moving}


def power(forces, q):
    return fsum(dot(f, v) for f, v in zip(forces, q))


def derivative(g, q, flow, physical, potentials):
    """Differentiate the scalar binding, independently of the scatter."""
    result = {}
    for key in COMPONENTS:
        mass, shape, lab = [], [], []
        if key in potentials:
            phi = potentials[key]
            for (i, j, d, area), (speed, flux), face in zip(
                    g.faces, flow[2], phi[len(g.mass):]):
                mass.append((phi[j]-phi[i])*flux)
                shape.append(area*speed*(g.rho[i]*(face-phi[i])-g.rho[j]*(face-phi[j])))
                lab.append(area*(g.rho[i]*q[i][d]+g.rho[j]*q[j][d])*(phi[i]-phi[j])/2)
            close(fsum(mass), dot(flow[1], phi[:N]), "mass derivative")
        dm = -power(physical[key][N:], q[N:])
        result[key] = dict(mass=fsum(mass), shape=fsum(shape), point=dm,
                           abs_mass=fsum(map(abs, mass)), abs_shape=fsum(map(abs, shape)),
                           rate=fsum(mass+shape+[dm]))
        if key == "gp":
            result[key]["lab_gas_power"] = fsum(lab)
    return result


def central(g, q, flow, order, h):
    left, right = (spectral(g.shifted(q, flow, t), order, True) for t in (-h, h))
    return {key: (right[key]-left[key])/(2*h) for key in COMPONENTS}


def kinetic(g, q, pressure, force, a):
    """Fixed-mass source algebra. The kinetic change uses the midpoint velocity."""
    require(isfinite(a) and a > 0 and len(pressure) == N, "source inputs")
    p_error, entropy, work = [], [], []
    gamma = 5/3
    for v, m, p, vel, f in zip(g.v, g.mass, pressure, q, force):
        require(isfinite(p) and p > 0, "source pressure")
        impulse = [a*2**-12*x for x in f]
        after = add(vel, impulse, 1/m)
        change = dot(impulse, add(vel, after))/2
        e0 = p*v/(gamma-1)+m*dot(vel, vel)/2
        p1 = (gamma-1)*(e0+change-m*dot(after, after)/2)/v
        p_error.append(close(p1, p, "fixed-mass source pressure"))
        entropy.append(close(log(p1/p), 0., "fixed-mass source log entropy"))
        work.append(change)
    return dict(max_pressure_error=max(p_error), max_log_entropy_change=max(entropy),
                gas_kinetic_work=fsum(work))


def force_error(masses, f, reference):
    norm2, delta2 = [], []
    for m, x, y in zip(masses, f, reference):
        delta = add(x, y, -1.)
        norm2.append(dot(y, y)/m)
        delta2.append(dot(delta, delta)/m)
    rms = sqrt(fsum(delta2)/fsum(masses))
    original = sqrt(fsum(norm2)/fsum(masses))
    return dict(reference_rms=original, error_rms=rms,
                relative_rms=rms/original if original > TOL else None,
                max_error=max(sqrt(d/m) for d, m in zip(delta2, masses)))


def combine(terms):
    return [tuple(map(fsum, zip(*group))) for group in zip(*(terms[k] for k in COMPONENTS))]


def audit(g, q, pressure, a, fields, order):
    energy, physical, potentials, reaction = fields
    methods = operators(g, physical, potentials, reaction)
    flow = g.flow(q)
    rates = derivative(g, q, flow, physical, potentials)
    wide, short = [central(g, q, flow, order, h) for h in (H, H/2)]
    boosted = [add(v, (1/8, -1/4, 1/16)) for v in q]
    boost_flow = g.flow(boosted)
    moved = derivative(g, boosted, boost_flow, physical, potentials)
    for (_, f), (_, z) in zip(flow[2], boost_flow[2]):
        close(f, z, "boosted face mass")
    for key in COMPONENTS:
        d = (4*short[key]-wide[key])/3
        rates[key].update(energy=energy[key], central_h=wide[key], central_half_h=short[key],
                          extrapolated=d, fd_error=close(d, rates[key]["rate"],
                                                         "energy derivative "+key, FD_TOL),
                          boost_error=close(moved[key]["rate"], rates[key]["rate"],
                                            "boosted derivative "+key))
    total = combine(physical)
    report = {}
    for name, results in methods.items():
        rows = {}
        for key in (*COMPONENTS, "total"):
            if key == "total":
                forces, reference = combine(results), total
                d = fsum(x["rate"] for x in rates.values())
            else:
                forces, reference, d = results[key], physical[key], rates[key]["rate"]
            net = tuple(map(fsum, zip(*forces)))
            close(sqrt(dot(net, net)), 0., name+" net "+key)
            p, b = power(forces[:N], q[:N]), power(forces[N:], q[N:])
            close(p+b, power(forces, boosted), name+" boosted power "+key)
            if name == "moving":
                close(p+b, -d, "moving power "+key)
            if name == "laboratory" and key == "gp":
                close(p, rates[key]["lab_gas_power"], "laboratory cross power")
            rows[key] = dict(net=net, gas_power=a*p, dm_power=a*b,
                             binding_rate=a*d, residual=a*(p+b+d),
                             gas=force_error(g.mass[:N], forces[:N], reference[:N]),
                             dm=force_error(g.mass[N:], forces[N:], reference[N:]))
        report[name] = rows
    return dict(abs_face_mass_rate=fsum(abs(j) for _, j in flow[2]),
                unscaled=rates, methods=report,
                source=kinetic(g, q, pressure, combine(methods["moving"]), a))


def snapshot(v, frame, order):
    state, bodies, _, _ = frame
    gas, dm = bodies["gas"], bodies["dm"]
    planes = [[gas[j*stride][axis] for j in AXES] for stride, axis in zip(STRIDE, v.XYZ)]
    g = Grid(planes, [r["mass"] for r in gas], [v.vector(r) for r in dm],
             [r["mass"] for r in dm])
    for i, body in enumerate(gas):
        close(g.v[i], body["volume"], "rebuilt volume")
        for d, axis in enumerate(v.XYZ):
            close(g.c[i][d], body["c"+axis], "rebuilt centroid")
    q = [v.gas_q(r) for r in gas]+[v.vector(r, v.Q) for r in dm]
    probe = [add(q[i], (0.025*sin(tau*(c[0]+c[1])), 0., 0.))
             for i, c in enumerate(g.c)]+q[N:]
    pressure = [r["pressure"] for r in gas]
    fields = spectral(g, order)
    rows = {k: audit(g, vel, pressure, state["a"], fields, order)
            for k, vel in (("archived", q), ("transverse_probe", probe))}
    require(rows["transverse_probe"]["abs_face_mass_rate"] > TOL, "inactive velocity probe")
    return dict(state_sha256=state["sha"], a=state["a"], tau=state["tau"],
                i=state["i"], **rows)


def review(directory):
    parent = Path(__file__).resolve().parents[1]
    require(sha256((parent/"review.py").read_bytes()).hexdigest() == READER,
            "parent reader identity")
    sys.path.insert(0, str(parent))
    import review as v
    raw = (directory/"provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == MANIFEST, "parent manifest identity")
    meta = json.loads(raw, object_pairs_hook=v.unique)
    verified = v.review(directory, "expanding")
    require(verified["passed"], "parent trajectories")
    samples = {}
    for case, indices in ((("static", "uniform", 30, 2), (0,)),
                          (("static", "offset", 30, 4), (0, 4)),
                          (("expanding", "offset", 30, 4), (0, 4))):
        key = v.name(case)
        run = meta["runs"][key]
        _, frames = v.read(v.receipt(directory, case, run, verified["binary"]), case)
        samples[key] = dict(output_sha256=run["output_sha256"],
                            snapshots=[snapshot(v, frames[i], 12) for i in indices])
    return dict(manifest_sha256=MANIFEST, reader_sha256=READER, revision=verified["revision"],
                binary=verified["binary"], max_mode=12, gaussian_length=1.5/30,
                analytic_kernel_only=True, samples=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
