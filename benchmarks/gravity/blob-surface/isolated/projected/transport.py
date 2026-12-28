"""Decompose the kinetic minus signed face work on a recorded uniform periodic grid."""
import math

LIMIT = 1e-10
PARTS = ("time", "outer", "interior", "transfer")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def decompose(grid, opening, closing, psi, faces):
    """The two kicks supply tuples of (midpoint integrated momentum, raw acceleration)."""
    n, dt = grid.n, grid.dt
    count = n**3
    require(len(opening) == len(closing) == len(psi) == count and len(faces) == len(grid.faces) == 3*count,
            "incomplete step")
    p = [tuple((a+b)/2 for a, b in zip(left, right)) for (left, _), (right, _) in zip(opening, closing)]
    kinetic = dt/2*math.fsum(x*y for states in (opening, closing) for v, g in states for x, y in zip(v, g))
    mean, outer, interior, gradient = [], [], [], []
    for i, vector in enumerate(p):
        for k, stride in enumerate((1, n, n*n)):
            x = i//stride % n
            left = i-stride if x else i+(n-1)*stride
            right = i+stride if x < n-1 else i-(n-1)*stride
            g = (opening[i][1][k]+closing[i][1][k])/2
            centered = (psi[left]-psi[right])*n/2
            amount = dt*vector[k]
            mean.append(amount*g)
            gradient.append(amount*centered)
            (outer if x in (0, n-1) else interior).append(amount*(g-centered))
    centered_flux, accepted = [], []
    for lo, hi, *image in grid.faces:
        axis = next(k for k, stride in enumerate((1, n, n*n)) if lo//stride % n != hi//stride % n)
        normal = hi//(n**axis) % n - lo//(n**axis) % n + n*image[axis]
        require(abs(normal) == 1, "invalid periodic face normal")
        drop = psi[lo]-psi[hi]
        centered_flux.append(dt*n/2 * normal*(p[lo][axis]+p[hi][axis])*drop)
        accepted.append(faces[lo, hi][0][0]*drop)
    center, work = math.fsum(centered_flux), math.fsum(accepted)
    terms = dict(time=kinetic-math.fsum(mean), outer=math.fsum(outer),
                 interior=math.fsum(interior), transfer=center-work)
    residual = abs(kinetic-work-math.fsum(terms.values()))
    gradient_error = abs(math.fsum(gradient)-center)
    require(residual < LIMIT and gradient_error < LIMIT, "centered work does not close")
    return dict(kinetic=kinetic, face=work, centered=center, deficit=kinetic-work,
                residual=residual, gradient_error=gradient_error, **terms)


def evaluate(before, after, prev, work, faces, grid):
    import isolated as iso

    def midpoint(cell, sign):
        impulse, _ = iso.kinetic(cell, grid.dt, sign)
        return iso.add(cell.q[1:4], iso.mul(sign/2, impulse)), cell.g

    psi = [(a+b)/2 for a, b in zip(prev.phi, work.phi)]
    row = decompose(grid, [midpoint(c, 1) for c in before], [midpoint(c, -1) for c in after], psi, faces)
    require(abs(row["face"]+work.u-prev.u) < LIMIT and
            abs(row["face"]-math.fsum(work.opening+work.closing)) < LIMIT, "isolated work")
    changes = []
    for end, energy in zip(after, work.closing):
        heat = energy-iso.kinetic(end, grid.dt, -1)[1]
        m, *p, e = end.q
        u = e-math.fsum(x*x for x in p)/(2*m)-grid.volume*math.fsum(x*x for x in end.b)/2
        changes.append(-m*math.log1p(-heat/u)/(iso.GAMMA-1))
    row.update(entropy_change=iso.thermal(after, grid.volume)["entropy"] -
               iso.thermal(before, grid.volume)["entropy"], entropy_kick=math.fsum(changes),
               thermal_kick=-row["deficit"])
    return row
