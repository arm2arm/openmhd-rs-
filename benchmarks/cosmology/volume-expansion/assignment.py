#!/usr/bin/env python3
"""Replay volume CIC and the direct particle short binding from C2 endpoints."""

import argparse
import cmath
from hashlib import sha256
import itertools
import json
import math
from pathlib import Path

import review as v


# Report the discrepancies even if this arithmetic comparison is missed.
TOL = 1e-14


def hats(x, width, n):
    """Average each unit-height linear hat on one interval, wrapping node IDs."""
    v.require(n >= 3 and math.isfinite(x) and 0 <= width <= 1, "invalid CIC interval")
    center = (x % 1)*n
    if width == 0:
        i = math.floor(center)
        r = center-i
        return {i % n: 1-r, (i+1) % n: r}
    lower, upper = center-n*width/2, center+n*width/2
    v.require(upper > lower, "unresolved gas interval")
    weights = {}
    for i in range(math.floor(lower), math.ceil(upper)):
        lo, hi = max(lower, i), min(upper, i+1)
        # Trapezoidal integration is exact on this linear piece.
        fraction = (hi-lo)/(upper-lower)
        r = ((lo-i)+(hi-i))/2
        for j, w in ((i % n, 1-r), ((i+1) % n, r)):
            weights[j] = weights.get(j, 0.) + fraction*w
    v.require(min(weights.values()) >= 0 and abs(math.fsum(weights.values())-1) <= TOL,
              "unbalanced CIC interval")
    return weights


def stencil(axes, n):
    # Lexicographic (x,y,z) throughout this independent transform.
    return {(i*n+j)*n+k: a*b*c for (i, a), (j, b), (k, c) in
            itertools.product(*(axis.items() for axis in axes)) if a*b*c}


def assignments(bodies, n):
    """Use the adjoining generator bisectors rather than any saved grid weights."""
    gas = bodies["gas"]
    rows = []
    for j, cell in enumerate(gas):
        widths, axes = [], []
        for coord, stride in zip(v.XYZ, (1, 3, 9)):
            plane = j//stride % 3
            lo = gas[j+(2 if plane == 0 else -1)*stride][coord] - (plane == 0)
            hi = gas[j+(-2 if plane == 2 else 1)*stride][coord] + (plane == 2)
            center = (lo+2*cell[coord]+hi)/4
            width = (hi-lo)/2
            v.near(center, cell["c"+coord], "generator bisectors", TOL)
            widths.append(width)
            axes.append(hats(center, width, n))
        v.near(widths[0], cell["width"], "x width", TOL)
        v.near(math.prod(widths), cell["volume"], "cell volume", TOL)
        rows.append((cell["mass"], stencil(axes, n)))
    points = [(p["mass"], stencil([hats(p[k], 0, n) for k in v.XYZ], n))
              for p in bodies["dm"]]
    return dict(gas=rows, dm=points)


def deposit(rows, n):
    grid = [0.] * n**3
    for m, w in rows:
        v.require(m > 0 and math.isfinite(m) and w and min(w.values()) >= 0, "CIC source")
        v.near(math.fsum(w.values()), 1., "CIC partition", TOL)
        for j, a in w.items():
            grid[j] += m*a
    return grid


class Green:
    """Periodic Gaussian split in a unit cube, using unnormalized transforms."""

    def __init__(self, n, numpy=None):
        self.n, self.np = n, numpy
        wave = [math.tau*(i if i <= n//2 else i-n) for i in range(n)]
        gain = [math.exp(-(1.5*k/n)**2)*(k/(2*n)/math.sin(k/(2*n)))**4
                if k else 1. for k in wave]
        self.kernel = []
        for i, j, k in itertools.product(range(n), repeat=3):
            k2 = wave[i]**2 + wave[j]**2 + wave[k]**2
            self.kernel.append(-4*math.pi*gain[i]*gain[j]*gain[k]/k2 if k2 else 0.)
        self.lag = self.transform(self.kernel, 1)

    def transform(self, values, sign):
        n = self.n
        if self.np is not None:
            fft = self.np.fft
            data = self.np.reshape(values, (n, n, n))
            out = fft.fftn(data) if sign == -1 else fft.ifftn(data)*n**3
            return out.ravel().tolist()
        # Portable slow path, also used for the analytic controls. Rotate the
        # transformed trailing axis to the front, returning to xyz after 3 passes.
        roots = [cmath.exp(sign*1j*math.tau*i/n) for i in range(n)]
        matrix = [[roots[(j*k) % n] for j in range(n)] for k in range(n)]
        for _ in range(3):
            lines = [values[i:i+n] for i in range(0, len(values), n)]
            values = [sum(a*b for a, b in zip(line, weights))
                      for weights in matrix for line in lines]
        return values

    def potential(self, mass):
        v.require(len(mass) == self.n**3, "deposit length")
        modes = self.transform(mass, -1)
        field = self.transform([z*k for z, k in zip(modes, self.kernel)], 1)
        return [v.real for v in field]

    def diagonal(self, points):
        """Remove the entire point self quadratic, including off-node products."""
        n = self.n

        def lag(i, j):
            ix, iy, iz = i//(n*n), i//n % n, i % n
            jx, jy, jz = j//(n*n), j//n % n, j % n
            return self.lag[(((ix-jx) % n)*n + (iy-jy) % n)*n + (iz-jz) % n].real

        return math.fsum(0.5*m*m*math.fsum(a*b*lag(i, j) for i, a in row.items()
                                        for j, b in row.items()) for m, row in points)


def short_pairs(points, n):
    """All unordered point pairs outside the spline, with the shifted cutoff."""
    rs = 1.5/n
    cutoff = 8*rs
    v.require(0.014 < cutoff < 0.5 and len(points) > 1, "short-pair domain")
    terms, closest = [], math.inf
    for x, y in itertools.combinations(points, 2):
        r = math.hypot(*(math.remainder(x[k]-y[k], 1.) for k in v.XYZ))
        v.require(math.isfinite(r) and r >= 2.8*0.005, "pair requires the spline branch")
        closest = min(closest, r)
        if r < cutoff:
            terms.append(x["mass"]*y["mass"]*(math.erfc(4)/cutoff-math.erfc(r/(2*rs))/r))
    return math.fsum(terms), len(terms), closest


def energy(green, weights):
    gas, dm = (deposit(weights[k], green.n) for k in v.SPECIES)
    pg, pd = green.potential(gas), green.potential(dm)
    potential = [x+y for x, y in zip(pg, pd)]
    total = [x+y for x, y in zip(gas, dm)]
    diagonal = green.diagonal(weights["dm"])
    terms = dict(deposited=v.dot(total, potential)/2, diagonal=diagonal,
                 gas_pm=v.dot(gas, pg)/2, mixed_pm=v.dot(gas, pd),
                 dm_pm=v.dot(dm, pd)/2-diagonal)
    return terms, potential, v.dot(dm, pg)-terms["mixed_pm"]


def boundary(green, frame):
    state, bodies, f, fields = frame
    weights = assignments(bodies, green.n)
    terms, potential, cross = energy(green, weights)
    terms["short_points"], count, closest = short_pairs(bodies["dm"], green.n)
    # The gas-only deposit includes self binding. Each mass derivative
    # contains one copy of the complete gas-particle cross term.
    sums = {k: math.fsum(p["mass"]*h["phi"] for p, h in zip(bodies[k], fields[k]))
            for k in v.SPECIES}
    mixed = sums["gas"]-2*f["u_gas"]
    saved = dict(deposited=f["pm_energy"], diagonal=f["diagonal"],
                 gas_pm=f["u_gas"]-f["short_gas"], mixed_pm=mixed-f["short_cross"],
                 dm_pm=(sums["dm"]-mixed)/2-f["short_points"], short_points=f["short_points"])
    errors = {key: terms[key]-saved[key] for key in terms}
    errors["cross_symmetry"] = cross
    errors["partition"] = math.fsum([terms["gas_pm"], terms["mixed_pm"], terms["dm_pm"],
                                     terms["diagonal"], -terms["deposited"]])
    report = dict(i=state["i"], a=state["a"], state=state["sha"], active_pairs=count,
                  minimum_separation=closest, replay=terms, errors=errors)
    return report, weights, potential, saved


def changes(old, new, left, right, a, b):
    """Exact polarization for one species, separating the gas face convention."""
    v.require(len(old) == len(new) > 0 and len(left) == len(right) > 0, "assignment inventory")
    mean = (a+b)/2
    rows = []
    for (m, x), (p, y) in zip(old, new):
        nodes = x.keys() | y.keys()
        dm = p-m
        transfer = -mean*dm*math.fsum((x.get(j, 0)+y.get(j, 0))*(left[j]+right[j])/4
                                     for j in nodes)
        motion = -mean*(m+p)/2*math.fsum((y.get(j, 0)-x.get(j, 0))*(right[j]+left[j])/2
                                         for j in nodes)
        # W_face uses the two gathered endpoint potentials, not the gather
        # of the midpoint mesh potential with midpoint weights.
        l = math.fsum(w*left[j] for j, w in x.items())
        r = math.fsum(w*right[j] for j, w in y.items())
        mixed = -mean*dm/4*math.fsum((y.get(j, 0)-x.get(j, 0))*(right[j]-left[j]) for j in nodes)
        scale = -(b-a)*dm*(r-l)/4
        face = -dm*(a*l+b*r)/2
        rows.append((transfer, motion, face, mixed, scale))
    weights, motion, face, mixed, scale = map(math.fsum, zip(*rows))
    return dict(transfer=weights, motion=motion, face=face, mixed=mixed, scale=scale,
                motion_l1=math.fsum(abs(r[1]) for r in rows))


def interval(before, after):
    x, w0, left, s0 = before
    y, w1, right, s1 = after
    a, b = x["a"], y["a"]
    mean = (a+b)/2
    gas, dm = (changes(w0[k], w1[k], left, right, a, b) for k in v.SPECIES)
    v.require(all(m == p for (m, _), (p, _) in zip(w0["dm"], w1["dm"])), "changed point masses")
    diagonal = mean*(y["replay"]["diagonal"]-x["replay"]["diagonal"])
    dm_net = dm["motion"]+diagonal
    total = math.fsum([gas["transfer"], gas["motion"], dm_net])

    def work(u, v):
        return -mean*math.fsum([v["deposited"], -u["deposited"], u["diagonal"], -v["diagonal"]])

    return dict(gas_transfer=gas["transfer"], gas_motion=gas["motion"], gas_motion_l1=gas["motion_l1"],
                dm_motion=dm["motion"], dm_motion_l1=dm["motion_l1"], diagonal_addback=diagonal,
                dm_net=dm_net, pm_total=total, pm_face=gas["face"], mixed_weight_potential=gas["mixed"],
                scale_covariance=gas["scale"], pm_face_minus_transfer=gas["face"]-gas["transfer"],
                face_closure=math.fsum([gas["face"], -gas["transfer"], -gas["mixed"], -gas["scale"]]),
                pm_closure=total-work(x["replay"], y["replay"]), archived_closure=total-work(s0, s1))


def reduce_case(green, frames):
    previous = None
    samples, steps = [], []
    for frame in frames:
        current = boundary(green, frame)
        if previous is not None:
            steps.append(interval(previous, current))
        samples.append(current[0])
        previous = current
    errors = {k: max(abs(s["errors"][k]) for s in samples) for k in samples[0]["errors"]}
    errors.update({k: max(abs(s[k]) for s in steps) for k in steps[0] if k.endswith("_closure")})
    signed = {k: math.fsum(s[k] for s in steps) for k in steps[0]}
    absolute = {k: math.fsum(abs(s[k]) for s in steps) for k in steps[0]}
    return dict(boundaries=samples, steps=steps, signed=signed, sum_absolute=absolute,
                maximum_absolute_errors=errors, arithmetic_passed=max(errors.values()) <= TOL)


def review(directory):
    manifest = (directory/"provenance.json").read_bytes()
    meta = json.loads(manifest, object_pairs_hook=v.unique)
    base = v.review(directory, "expanding")
    v.require(base["passed"], "original trajectory prerequisite")
    try:
        import numpy as np
    except ImportError:
        np = None
    plans = {n: Green(n, np) for n in (30, 33)}
    cases = {}
    for case in v.cases("expanding"):
        name = v.name(case)
        raw = v.receipt(directory, case, meta["runs"][name], base["binary"])
        _, frames = v.read(raw, case)
        cases[name] = reduce_case(plans[case[2]], frames)
    return dict(manifest=sha256(manifest).hexdigest(), revision=base["revision"],
                backend="numpy" if np is not None else "stdlib", tolerance=TOL, cases=cases,
                arithmetic_passed=all(r["arithmetic_passed"] for r in cases.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    report = review(parser.parse_args().rows)
    print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    raise SystemExit(0 if report["arithmetic_passed"] else 1)
