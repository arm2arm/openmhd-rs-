#!/usr/bin/env python3
"""Independent instantaneous gas force and power at the smooth C2 initial epoch."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path


SIDES = (16, 32, 64)
A, D = 0.25, 0.25/0.4
MEAN = 3/(8*math.pi)
GAS, DM = 0.16*MEAN, 0.84*MEAN
RADIUS = 2.8/16
MODES = 1024
SOURCES = ("smooth", "gas_layers", "dm_points")
FIELDS = ("force", "power", "covariance", "uniform_force")
# Positive abscissae and weights of Gauss-Legendre on [-1, 1].
GAUSS = ((0.1834346424956498, 0.3626837833783620),
         (0.5255324099163290, 0.3137066458778873),
         (0.7966664774136267, 0.2223810344533745),
         (0.9602898564975363, 0.1012285362903763))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def source_digest():
    return sha256(Path(__file__).read_bytes()).hexdigest()


def nodes(lo, hi, panels):
    half = (hi-lo)/(2*panels)
    for i in range(panels):
        centre = lo+(2*i+1)*half
        for z, w in GAUSS:
            yield centre-z*half, w*half
            yield centre+z*half, w*half


def shift(u):
    return 0. if u in (0., 0.5, 1.) else D * math.sin(math.tau*u)/math.tau


def label(x):
    if x in (0., 0.5, 1.):
        return x
    lo, hi = 0., 1.
    for _ in range(60):
        u = (lo+hi)/2
        if u+shift(u) < x:
            lo = u
        else:
            hi = u
    return (lo+hi)/2


def gas_cells(n, panels):
    """Integrate in the uniform mass label. Each inner list covers one Eulerian cell."""
    bounds = [label(i/n) for i in range(n+1)]
    cells = []
    for lo, hi in zip(bounds, bounds[1:]):
        samples = [(u+shift(u), math.sqrt(A)*shift(u), GAS*w) for u, w in nodes(lo, hi, panels)]
        m = GAS*(hi-lo)
        j = GAS*math.sqrt(A)*D*(math.cos(math.tau*lo)-math.cos(math.tau*hi))/math.tau**2
        require(abs(math.fsum(dm for _, _, dm in samples)-m) < 1e-14
                and abs(math.fsum(dm*q for _, q, dm in samples)-j) < 1e-14, "mass-label integral")
        cells.append((m, j/m, samples))
    return cells


def sinc(x):
    return math.sin(x)/x if x else 1.


def radial(panels):
    """Spherical shell mass of the compact cubic spline on t=r/R in [0,1]."""
    samples = [(RADIUS*t, w*t*t*(32-192*t*t+192*t**3 if t < 0.5 else 64*(1-t)**3))
               for t, w in nodes(0., 1., panels)]
    require(abs(math.fsum(w for _, w in samples)-1) < 1e-14, "spline normalization")
    return samples


def source_modes(n, cells, scale):
    # All three distributions are reflection symmetric. The paired modes
    # are real. No mode at k=0 contributes to the acceleration.
    shell = radial(256*scale)
    count = 4096*scale
    smooth_x = [i/count+shift(i/count) for i in range(count)]
    particles = [i/n+shift(i/n) for i in range(n)]
    for k in range(1, MODES+1):
        omega = math.tau*k
        kernel = math.fsum(w*sinc(omega*r) for r, w in shell)
        smooth = MEAN*math.fsum(math.cos(omega*x) for x in smooth_x)/count
        layer = sinc(math.pi*k/n)*math.fsum(m*math.cos(omega*(i+0.5)/n)
                                           for i, (m, _, _) in enumerate(cells))
        dm = DM*math.fsum(math.cos(omega*x) for x in particles)/n
        yield kernel, (smooth, layer, dm)


def moments(samples, mean_q):
    """Linear functionals of any acceleration field sampled as (dm, q, g)."""
    return (A*math.fsum(m*g for m, q, g in samples),
            A*math.fsum(m*q*g for m, q, g in samples),
            A*math.fsum(m*(q-mean_q)*g for m, q, g in samples))


def calculate(n, scale):
    cells = gas_cells(n, 512*scale//n)
    modes = list(source_modes(n, cells, scale))
    # For sin(2 pi k x), compose each target functional with all
    # three independent sources before summing the positive modes.
    partial = {s: {k: [] for k in FIELDS} for s in SOURCES}
    full = {s: {k: [] for k in FIELDS} for s in SOURCES}
    for i, (mass, qbar, samples) in enumerate(cells):
        basis = []
        for k in range(1, MODES+1):
            omega = math.tau*k
            values = [(dm, q, math.sin(omega*x)) for x, q, dm in samples]
            uniform = A*mass*math.sin(omega*(i+0.5)/n)*sinc(math.pi*k/n)
            basis.append((*moments(values, qbar), uniform))
        for j, source in enumerate(SOURCES):
            for col, field in enumerate(FIELDS):
                terms = [-4*kernel*rho[j]*target[col]/k
                         for k, ((kernel, rho), target) in enumerate(zip(modes, basis), 1)]
                partial[source][field].append(math.fsum(terms[:MODES//2]))
                full[source][field].append(math.fsum(terms))
    slopes = {s: 8*math.pi*math.fsum(abs(kernel*rho[j]) for kernel, rho in modes)
              for j, s in enumerate(SOURCES)}
    return cells, modes, partial, full, slopes


def difference(left, right, masses):
    # Divide by a*m to expose field errors rather than errors that shrink with cell mass.
    return {f: max(abs(left[s][f][i]-right[s][f][i])/(A*m)
                   for s in SOURCES for i, m in enumerate(masses)) for f in FIELDS}


def limits(result):
    n = result["side"]
    require(n in SIDES and result["modes"] == MODES and result["source"] == source_digest(),
            "unexpected side, modes or source")
    for group in ("quadrature_change", "mode_change"):
        delta = result[group]
        require(set(delta) == set(FIELDS) and all(0 <= x < 1e-10 for x in delta.values()), group)
    require(0 <= result["spline_change"] < 1e-10, "radial quadrature")
    require(len(result["mass"]) == len(result["q"]) == n
            and all(m > 0 for m in result["mass"])
            and abs(math.fsum(result["mass"])-GAS) < 1e-14, "gas inventory")
    for source in SOURCES:
        fields = result["fields"][source]
        slope = result["slope_bound"][source]
        require(0 <= slope < math.inf and set(fields) == set(FIELDS), "slope or fields")
        for field in FIELDS:
            row = fields[field]
            require(len(row) == n and all(map(math.isfinite, row)), "target count")
            sign = -1 if field in ("force", "uniform_force") else 1
            require(max(abs(x-sign*y) for x, y in zip(row, reversed(row))) < 1e-14,
                    f"{source} {field} reflection")
        require(abs(math.fsum(fields["force"])) < 1e-14, "net force")
        for i, (m, q) in enumerate(zip(result["mass"], result["q"])):
            cov = fields["covariance"][i]
            require(abs(fields["power"][i]-q*fields["force"][i]-cov) < 1e-14,
                    "covariance identity")
            # Grüss bound, using the derivative of the finite Fourier field.
            require(abs(cov) <= A*m*(5/6)*slope/(4*n*n)+1e-14, "covariance bound")
            if source == "smooth":
                require(abs(cov) <= (25/192)*m/(n*n)+1e-14, "smooth density bound")


def run(n):
    _, coarse_modes, _, coarse, _ = calculate(n, 1)
    cells, modes, partial, full, slopes = calculate(n, 2)
    mass = [m for m, _, _ in cells]
    result = dict(source=source_digest(), side=n, modes=MODES, mass=mass,
                  q=[q for _, q, _ in cells], fields=full, slope_bound=slopes,
                  quadrature_change=difference(coarse, full, mass),
                  mode_change=difference(partial, full, mass),
                  spline_change=max(abs(a[0]-b[0]) for a, b in zip(coarse_modes, modes)))
    limits(result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("side", type=int, choices=SIDES)
    print(json.dumps(run(parser.parse_args().side), indent=2, allow_nan=False))
