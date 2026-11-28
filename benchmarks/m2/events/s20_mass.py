"""Enclose the analytic centroid and surface mass exchanges on the actual S20 DE path."""

from fractions import Fraction as F
from functools import lru_cache
from math import factorial

from s20_area import bounds_text, rounded, weight_moments
from s20_reference import (
    det,
    dot,
    exact,
    minus,
    need,
    oracle,
    plus,
    scale,
    solve,
    sqrt_bounds,
)


def span(a, b):
    return (a, b) if a <= b else (b, a)


def add(a, b):
    return a[0] + b[0], a[1] + b[1]


def neg(a):
    return -a[1], -a[0]


def by(a, x):
    return span(a[0] * x, a[1] * x)


def product(a, b):
    terms = (a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1])
    return min(terms), max(terms)


def magnitude(a):
    return min(abs(a[0]), abs(a[1])) if a[0] * a[1] > 0 else F(0), max(
        abs(a[0]), abs(a[1])
    )


def scalar(x):
    return x, x


def outward(a):
    return rounded(a[0], False), rounded(a[1], True)


@lru_cache(maxsize=1)
def tau():
    # Machin's formula with rational alternating-series endpoints.
    def atan(d):
        t = F(1, d)
        s = t
        for k in range(1, 60):
            t *= F(-(2 * k - 1), d * d * (2 * k + 1))
            if abs(t) < F(1, 2**96):
                return span(s, s + t)
            s += t
        raise ArithmeticError("arctangent enclosure")

    return outward(add(by(atan(5), 32), by(atan(239), -8)))


def trig(turns, cosine):
    """Bound sin or cos over a range in turns using the midpoint and |f'| <= 1."""
    center = sum(turns) / 2
    quarter = (4 * center + F(1, 2)) // 1
    remainder = center - F(quarter, 4)
    a, b = tau()
    # Round the midpoint argument once and charge the discarded distance.
    mid = (a + b) / 2 * remainder
    grid = 1 << 64
    x = F((mid * grid) // 1, grid)
    need(abs(x) <= 1, "reduced quadrant")
    quadrant = (quarter + int(cosine)) % 4
    first = 1 if quadrant % 2 == 0 else 0
    # sin(x) through x^13; cos(x) through x^12. The degree-13
    # Taylor polynomial has remainder at most 1/14! for |x|<=1.
    value = F(0)
    for i in range(6, -1, -1):
        value = value * x * x + F((-1) ** i, factorial(2 * i + first))
    value *= x if first else 1
    if quadrant >= 2:
        value = -value
    err = (
        F(1, factorial(14))
        + abs(mid - x)
        + abs(remainder) * (b - a) / 2
        + b * (turns[1] - turns[0]) / 2
    )
    return outward((max(F(-1), value - err), min(F(1), value + err)))


def component_sum(terms):
    lo = hi = F(0)
    for l, h in terms:
        lo += l
        hi += h
    return lo, hi


def mass_bounds(centroid, all_points, hessian, covariance):
    """Signed and absolute means use separate enclosures when flux crosses zero."""
    rem = hessian * covariance / 2
    surf = add(centroid, (-rem, rem))
    surf = max(surf[0], all_points[0]), min(surf[1], all_points[1])
    need(surf[0] <= surf[1], "consistent independent surface enclosures")
    net_absolute = magnitude(surf)
    surface_absolute = (
        net_absolute
        if all_points[0] * all_points[1] >= 0
        else (net_absolute[0], magnitude(all_points)[1])
    )
    return {
        "I_cent": centroid,
        "Jcent": magnitude(centroid),
        "I_surface": surf,
        "Jface": net_absolute,
        "Jsurf": surface_absolute,
    }


def flux_factors(literal, certificate):
    """Return slab enclosures after cancelling the area and unit-normal magnitudes."""
    need(
        literal["periodic"]
        and exact(literal["t0"]) == 0
        and certificate == oracle(literal),
        "certified original periodic path",
    )
    dt = exact(literal["dt"])
    p = [tuple(map(exact, row["position"])) for row in literal["sites"][:5]]
    a, b, c, d, e = p
    w = tuple(map(exact, literal["sites"][4]["velocity"]))
    dc = scale(w, dt)
    normals = [minus(v, d) for v in (a, b, c)]
    affine = list(zip(*normals))
    origin = plus(d, solve(normals, [dot(n, n) / 2 for n in normals]))
    axes = [solve(normals, [F(i == j) for i in range(3)]) for j in range(3)]
    alpha = solve(affine, minus(e, d))
    dalpha = solve(affine, dc)
    qa, qb, qc = map(F, certificate["predicate_coefficients"])
    mid = -qb / (2 * qa)
    minval = qc - qb * qb / (4 * qa)
    radius = sqrt_bounds(-minval / qa)
    need(
        certificate["root_s_bounds"]
        == [
            bounds_text(add(scalar(mid), neg(radius))),
            bounds_text(add(scalar(mid), radius)),
        ],
        "event root identity",
    )
    fp = {k: exact(v) for k, v in literal["field_parameters"].items()}
    flow = tuple(fp[k] for k in ("vx", "vy", "vz"))
    amps = tuple(fp[k] for k in ("rho_x", "rho_y", "rho_z"))
    rho0 = fp["rho0"]
    rho_span = rho0 - sum(map(abs, amps)), rho0 + sum(map(abs, amps))
    need(rho_span[0] > 0, "prescribed density is strictly positive")
    # Operator norm bounds for the position derivatives of density.
    t = tau()[1]
    grad = t * sum(map(abs, amps))
    hess = t * t * max(map(abs, amps))
    wnorm = sqrt_bounds(dot(w, w))[1]

    def factors(z):
        s = add(scalar(mid), product(z, radius))
        ss = magnitude(z)
        f = by((1 - ss[1] ** 2, 1 - ss[0] ** 2), minval)
        vertices = []
        inv = scalar(F(1))
        for j, axis in enumerate(axes):
            coefficient = add(scalar(alpha[j]), by(s, dalpha[j]))
            need(coefficient[0] > 0, "strictly positive cone coefficient")
            inverse = (1 / coefficient[1], 1 / coefficient[0])
            inv = product(inv, inverse)
            offset = by(product(f, inverse), F(1, 2))
            vertices.append(
                [add(scalar(o), by(offset, n)) for o, n in zip(origin, axis)]
            )
        centroid = [
            by(component_sum(v[j] for v in vertices), F(1, 3)) for j in range(3)
        ]
        epos = [add(scalar(x), by(s, v)) for x, v in zip(e, dc)]

        # L(x) = v.(E-D) - w_E.(E-x) with D at rest. Area contains
        # |E-D| and the normal component of relative velocity contains its reciprocal.
        def relative(x):
            return component_sum(
                add(by(add(y, scalar(-dj)), vj), by(add(y, neg(xj)), -wj))
                for y, dj, vj, xj, wj in zip(epos, d, flow, x, w)
            )

        at_vertices = [relative(v) for v in vertices]
        lspan = (min(l for l, h in at_vertices), max(h for l, h in at_vertices))
        rho = scalar(rho0)
        for j, (xj, vj, amp) in enumerate(zip(centroid, flow, amps)):
            coord = add(xj, by(s, -dt * vj))
            rho = add(rho, by(trig(coord, j == 1), amp))
        cent = product(rho, relative(centroid))
        # For a triangle, trace(covariance)=sum_i |vertex_i-centroid|²/12.
        # Linear Taylor terms integrate to zero about the actual area centroid.
        covariance = (
            sum(
                magnitude(add(x, neg(c)))[1] ** 2
                for v in vertices
                for x, c in zip(v, centroid)
            )
            / 12
        )
        second = magnitude(lspan)[1] * hess + 2 * wnorm * grad
        bounded = mass_bounds(cent, product(rho_span, lspan), second, covariance)
        return {k: outward(product(inv, pair)) for k, pair in bounded.items()}

    prefactor = dt * minval * minval / (8 * abs(det(normals)))
    return factors, prefactor, radius


def integrate(literal, certificate, levels=(32, 128, 512, 2048)):
    factors, scale, radius = flux_factors(literal, certificate)
    need(
        levels
        and all(type(n) is int and n > 0 for n in levels)
        and list(levels) == sorted(set(levels)),
        "increasing positive subdivisions",
    )
    reports = []
    keys = ("I_cent", "Jcent", "I_surface", "Jface", "Jsurf")
    common = {name: None for name in keys}
    for n in levels:
        total = {name: scalar(F(0)) for name in keys}
        for j in range(n):
            z0, z1 = F(2 * j, n) - 1, F(2 * (j + 1), n) - 1
            mass = weight_moments(z1)[0] - weight_moments(z0)[0]
            bounded = factors((z0, z1))
            for name in keys:
                total[name] = add(total[name], by(bounded[name], mass))
        closed = {
            name: outward(product(by(radius, scale), pair))
            for name, pair in total.items()
        }
        for name, pair in closed.items():
            old = common[name]
            common[name] = (
                pair if old is None else (max(old[0], pair[0]), min(old[1], pair[1]))
            )
            need(
                common[name][0] <= common[name][1], "nonintersecting independent levels"
            )
        reports.append(
            {
                "bins": n,
                "integrals": {name: bounds_text(p) for name, p in closed.items()},
            }
        )
        if n >= 128 and all(
            common[name][0] > 0
            and (common[name][1] - common[name][0]) / common[name][0] <= F(1, 1000)
            for name in ("Jcent", "Jsurf")
        ):
            break
    need(
        all(
            common[name][0] > 0
            and (common[name][1] - common[name][0]) / common[name][0] <= F(1, 1000)
            for name in ("Jcent", "Jsurf")
        ),
        "unresolved mass exposure at maximum subdivision",
    )
    full = factors((F(-1), F(1)))
    # The two root brackets have total physical duration 2*dt*(wh-wl).
    # W(z) <= 1 throughout the true contact; outside it the flux is zero.
    root_bound = {
        k: rounded(2 * (radius[1] - radius[0]) * scale * magnitude(q)[1], True)
        for k, q in full.items()
    }
    need(
        all(root_bound[k] <= common[k][0] / 10000 for k in ("Jcent", "Jsurf")),
        "mass root-neighborhood uncertainty",
    )
    need(
        common["Jsurf"][1] >= common["Jface"][0]
        and common["Jface"][1] >= magnitude(common["I_surface"])[0]
        and common["Jcent"][1] >= magnitude(common["I_cent"])[0],
        "flux cancellation inequalities",
    )
    return {
        "schema": "s20-de-analytic-mass-exchange-v1",
        "pair": certificate["pair"],
        "image": certificate["image"],
        "orientation": "outward from D to E",
        "payload_sha256": certificate["payload_sha256"],
        "physical_dt": str(exact(literal["dt"])),
        "levels": reports,
        "root_neighborhood_bounds": {k: str(v) for k, v in root_bound.items()},
        "physical_mass_exchange": {k: bounds_text(p) for k, p in common.items()},
    }
