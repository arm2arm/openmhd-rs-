"""Bounds on the entropy change for one fixed set of face transfers."""

import math


GAMMA = 5/3
TOL = 1e-10


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verdict(lower, upper):
    require(math.isfinite(lower) and math.isfinite(upper) and lower <= upper+TOL,
            "inconsistent entropy bounds")
    if upper < -TOL:
        return "excluded"
    if lower > TOL:
        return "feasible"
    return "unresolved"


def bound(mass, thermal, faces):
    """Return feasible gains and tangent upper bounds, including the equal split.

    Each entry in faces maps the ordered owner IDs to their signed total
    face work. The free variable is the departure from half on the first
    owner. Positive and negative work give the same symmetric capacity.
    """
    n = len(mass)
    require(n == len(thermal) and n > 0 and
            all(math.isfinite(v) and v > 0 for row in (mass, thermal) for v in row),
            "positive masses and thermal energies required")
    edges = []
    for (i, j), signed in sorted(faces.items()):
        require(type(i) is int and type(j) is int and 0 <= i < j < n and math.isfinite(signed),
                "invalid signed face")
        if signed:
            edges.append((i, j, abs(signed)/2))
    x = [0.] * len(edges)
    rows = []
    u = list(thermal)
    for sweep in range(5):
        if sweep:
            order = range(len(edges))
            for k in (order if sweep % 2 else reversed(order)):
                i, j, cap = edges[k]
                delta = (mass[i]*u[j]-mass[j]*u[i])/(mass[i]+mass[j])
                new = min(cap, max(-cap, x[k]+delta))
                shift = new-x[k]
                x[k] = new
                u[i] += shift
                u[j] -= shift
                require(min(u[i], u[j]) > 0, "nonpositive intermediate thermal state")

        # Reconstruct the feasible point independently of accumulated sweep updates.
        transfer = [[] for _ in range(n)]
        for (i, j, cap), dx in zip(edges, x):
            require(abs(dx) <= cap, "capacity exceeded")
            transfer[i].append(dx)
            transfer[j].append(-dx)
        changes = list(map(math.fsum, transfer))
        u = [e+dx for e, dx in zip(thermal, changes)]
        require(all(math.isfinite(v) and v > 0 for v in u), "invalid split energies")
        residual = math.fsum(changes)
        require(abs(residual) < TOL and abs(math.fsum(u)-math.fsum(thermal)) < TOL,
                "energy transfer failed to close")
        gain = math.fsum(m*math.log1p(dx/e) for m, dx, e in zip(mass, changes, thermal))/(GAMMA-1)
        g = [m/((GAMMA-1)*v) for m, v in zip(mass, u)]
        # Evaluate the support function using slack in the uphill direction.
        gap = math.fsum(((cap-dx)*(g[i]-g[j]) if g[i] >= g[j] else (cap+dx)*(g[j]-g[i]))
                        for (i, j, cap), dx in zip(edges, x))
        require(math.isfinite(gain) and math.isfinite(gap) and gap >= 0
                and (not rows or gain+TOL >= rows[-1]["gain"]), "invalid entropy improvement")
        rows.append(dict(sweep=sweep, gain=gain, gap=gap, upper=gain+gap,
                         energy_residual=residual, minimum_energy=min(u)))
    lower = max(r["gain"] for r in rows)
    upper = min(r["upper"] for r in rows)
    require(lower <= upper+TOL, "feasible entropy above tangent bound")
    return dict(nonzero_faces=len(edges), capacity=math.fsum(e[2] for e in edges),
                lower=lower, upper=upper, sweeps=rows)
