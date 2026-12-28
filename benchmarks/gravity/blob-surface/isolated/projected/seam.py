"""Sharp bound for opposite normal impulse reductions at periodic seams."""
import math

from transport import LIMIT, require


def optimum(m, p, n, q, u):
    """Pair masses and endpoint momenta, signed half difference of the impulses."""
    require(m > 0 and n > 0 and all(map(math.isfinite, (m, n, p, q, u))), "invalid pair")
    a = u*(p/m-q/n)
    b = .5*u*u*(1/m+1/n)
    require(math.isfinite(a) and math.isfinite(b), "nonfinite kinetic polynomial")
    t = min(1., max(0., a/(2*b))) if b else 0.
    return a*t, b*t*t, t*u


def bound(pairs, need):
    require(pairs and math.isfinite(need) and need > 0, "positive saving required")
    terms = [optimum(*pair) for pair in pairs]
    a = math.fsum(t[0] for t in terms)
    b = math.fsum(t[1] for t in terms)
    capacity = a-b
    require(0 <= b and 2*b <= a+LIMIT, "invalid saving curve")
    margin = capacity-need
    if margin <= LIMIT:
        return dict(a=a, b=b, capacity=capacity, margin=margin, factor=None, error=None,
                    verdict="excluded" if margin < -LIMIT else "unresolved")
    low, high = 0., 1.
    for _ in range(60):
        x = (low+high)/2
        if x*(a-x*b) < need:
            low = x
        else:
            high = x
    factor = (low+high)/2
    savings = []
    for (m, p, n, q, _), (_, _, u) in zip(pairs, terms):
        initial = p*p/(2*m) + q*q/(2*n)
        final = (p-factor*u)**2/(2*m) + (q+factor*u)**2/(2*n)
        savings.append(initial-final)
    error = abs(math.fsum(savings)-need)
    require(error < LIMIT, "kinetic witness")
    return dict(a=a, b=b, capacity=capacity, margin=margin, factor=factor, error=error,
                verdict="feasible")


def catalogue(grid, cells):
    seen, pairs = set(), []
    for lo, hi, *image in grid.faces:
        if not any(image):
            continue
        k = next(i for i, v in enumerate(image) if v)
        require(sum(abs(v) for v in image) == 1 and hi-lo == grid.n**k*(grid.n-1)
                and lo//(grid.n**k) % grid.n == 0, "opposite cells")
        for i in (lo, hi):
            require(i not in grid.regions["core"] and (i, k) not in seen, "overlapping impulse")
            seen.add((i, k))
        x, y = cells[lo], cells[hi]
        m, n = x.q[0], y.q[0]
        u = grid.dt/4*(m*x.g[k]-n*y.g[k])
        pairs.append((m, x.q[k+1], n, y.q[k+1], u))
    require(len(pairs) == 3*grid.n**2, "seam inventory")
    return pairs


def evaluate(before, after, prev, work, faces, grid):
    import isolated as iso

    changes, heat = [], []
    for cell, closing in zip(after, work.closing):
        delta = closing-iso.kinetic(cell, grid.dt, -1)[1]
        m, *p, e = cell.q
        u = e-math.fsum(x*x for x in p)/(2*m)-grid.volume*math.fsum(x*x for x in cell.b)/2
        require(u > 0 and u-delta > 0, "thermal energy after kinetic work")
        changes.append(-m*math.log1p(-delta/u)/(iso.GAMMA-1))
        heat.append(delta)
    lost = -math.fsum(heat)
    return dict(thermal_kick=-lost, entropy_kick=math.fsum(changes),
                entropy_change=iso.thermal(after, grid.volume)["entropy"] -
                iso.thermal(before, grid.volume)["entropy"], **bound(catalogue(grid, after), lost))
