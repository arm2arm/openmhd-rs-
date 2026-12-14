"""Initial predictions for the registered 8³ particle lattice, without an FFT."""
from itertools import product
from math import cos, fsum, pi, sin, sqrt, tau


def potential_error(m):
    """Relative RMS potential error using the Fourier power in all extra modes."""
    if m == 8:
        return 0.
    if m != 16:
        raise ValueError("unregistered particle to mesh spacing")
    # Sampling the eight nodes on a sixteen-node line multiplies density
    # by 1+(-1)^j. In 3-D each nonzero corner produces a copy of the
    # three source coefficients 1/8, 1, 1/8. Fold onto the discrete torus.
    power = []
    for dx, dy, dz in product((0, 8), repeat=3):
        if dx == dy == dz == 0:
            continue
        for q, coefficient in ((-1, .125), (0, 1.), (1, .125)):
            kx = (dx+q+8) % 16-8
            power.append((coefficient/(kx*kx+dy*dy+dz*dz))**2)
    return sqrt(fsum(power)/(2*.125**2))


def rates(n, m, rule):
    """Motion rate per unit time for speed 1/8, split into the fundamental and its alias."""
    if n not in (4, 8) or m not in (8, 16) or rule not in ("spectral", "constant", "linear"):
        raise ValueError("unregistered grids or interpolation")
    width = m//n
    sinc = sin(pi/n)/(pi/n)
    factor = .125*.12*.25*sinc**2

    def rate(k):
        # Integrate the symmetric two-cell mean by the trapezoid rule,
        # exact on the CIC interpolant. Both faces and density jumps only
        # sample the cell boundaries, where cos(7x) equals cos(x).
        omega = tau*k/m
        response = (.5+fsum(cos(omega*i) for i in range(1, width))
                    +.5*cos(omega*width))/width
        if rule == "linear":
            response *= 1+sin(pi*k/n)**2
        return factor*(1-response)/k**2

    # Transverse Nyquist modes average away on the aligned faces.
    # The pure longitudinal Nyquist term is constant on gas boundaries.
    return rate(1), rate(7) if m == 16 else 0.


def check_initial(case, initial):
    motion, rule, grid = case.removesuffix("-sub2").split("-")
    n, m = map(int, grid[1:].split("p"))
    fundamental, alias = rates(n, m, rule)
    if motion == "fixed":
        fundamental = alias = 0.
    for key, predicted in (("potential", potential_error(m)), ("analytic_rate", fundamental),
                           ("sampled_rate", fundamental+alias)):
        if not abs(initial[key]-predicted) <= 1e-12:
            raise ValueError("sampled mode prediction "+case+" "+key)
