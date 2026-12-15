"""Cartesian response of the split wave. All spatial weights are rational."""

from collections import defaultdict
from fractions import Fraction as Q
from functools import lru_cache
from itertools import product
import math

from oblique_wave import AMPLITUDE, E1, E2, K, LENGTH


RADII = (Q(4), Q(5, 2), Q(9, 4))
SIZES = (8, 16, 32, 64)
AXES = range(3)
TRANSVERSE = tuple(complex(v, -u) for u, v in zip(E1, E2))


def require(value, message):
    if not value:
        raise ValueError(message)


def basis(r):
    x, y, z = r
    return (1, x, y, z, x*x, y*y, z*z, x*y, x*z, y*z)


def solve(matrix, target):
    """Exact elimination for a ten-dimensional moment system."""
    rows = [[*map(Q, row), Q(v)] for row, v in zip(matrix, target)]
    for j in range(len(rows)):
        pivot = rows[j][j]
        require(pivot > 0, "positive definite quadratic moment matrix")
        rows[j] = [x/pivot for x in rows[j]]
        for k, row in enumerate(rows):
            if k != j and row[j]:
                rows[k] = [a-row[j]*b for a, b in zip(row, rows[j])]
    return [row[-1] for row in rows]


@lru_cache(maxsize=None)
def derivative(radius):
    """Return one exact derivative row in grid units. Rotate it for y and z."""
    width = math.ceil(radius)
    weight = {}
    for r in product(range(1-width, width), repeat=3):
        q = Q(sum(x*x for x in r))/radius**2
        if q < 1:
            weight[r] = (1-q)**4
    cols = list(zip(*(basis(r) for r in weight)))
    matrix = [[sum(w*x*y for w, x, y in zip(weight.values(), a, b)) for a in cols] for b in cols]
    # Integral over x=1/2, -1/2 <= y,z <= 1/2. Reflect for x=-1/2.
    face = (1, Q(1, 2), 0, 0, Q(1, 4), Q(1, 12), Q(1, 12), 0, 0, 0)
    coeff = solve(matrix, face)
    w = {r: a*sum(c*b for c, b in zip(coeff, basis(r))) for r, a in weight.items()}
    require(tuple(sum(w[r]*v for r, v in zip(w, col)) for col in cols) == face, "face moments")
    row = defaultdict(Q)
    for (x, y, z), plus in w.items():
        minus = w[-x, y, z]
        row[x, y, z] += (plus-minus)/2
        row[x+1, y, z] += minus/2
        row[x-1, y, z] -= plus/2
    require(all(row.get(tuple(-x for x in r)) == -a for r, a in row.items()), "odd derivative")
    moments = tuple(sum(a*basis(r)[i] for r, a in row.items()) for i in range(10))
    require(moments == (0, 1, 0, 0, 0, 0, 0, 0, 0, 0), "quadratic derivative moments")
    return len(w), tuple((r, a) for r, a in row.items() if a)


def symbol(n, radius, k=K):
    """Evaluate the imaginary derivative and the real screen diagonal divided by volume."""
    require(n in SIZES and radius in RADII, "registered regular support")
    _, stencil = derivative(radius)
    vector, norms = [], []
    for axis in AXES:
        row = defaultdict(Q)
        for r, a in stencil:
            # Merge the two periodic images at half a box before squaring.
            key = tuple(r[(i-axis) % 3] % n for i in AXES)
            row[key] += a
        norms.append(sum(a*a for a in row.values())*n**2)
        vector.append(n*math.fsum(float(a)*math.sin(math.tau*(sum(i*j for i, j in zip(k, r)) % n)/n)
                                  for r, a in row.items()))
    require(norms[0] == norms[1] == norms[2] > 0, "positive isotropic folded diagonal")
    return tuple(vector), float(norms[1]+norms[2])


def curl(d, a):
    return tuple(1j*(d[i-2]*a[i-1]-d[i-1]*a[i-2]) for i in AXES)


def physical(amplitude, turn):
    phase = math.tau*turn
    return [AMPLITUDE*(a.real*math.cos(phase)-a.imag*math.sin(phase)) for a in amplitude]


def norm(a):
    return math.hypot(*map(abs, a))


def subtract(a, b):
    return tuple(x-y for x, y in zip(a, b))


def modes(n, radius):
    d, diagonal = symbol(n, radius)
    square = math.fsum(x*x for x in d)
    require(square > 0, "resolved nonzero Fourier direction")
    avg = math.prod(math.sin(x)/x for x in (math.pi*k/n for k in K))
    target = tuple(avg*a for a in TRANSVERSE)
    sampled = tuple(a/(math.tau*LENGTH) for a in TRANSVERSE)

    def correct(screen, count):
        # C = i [d]x is Hermitian. C*C has eigenvalue |d|^2 on the
        # transverse plane and zero along d. C*error lies on the plane.
        a = sampled
        for _ in range(count):
            rhs = curl(d, subtract(target, curl(d, a)))
            a = tuple(x+y/(square+screen) for x, y in zip(a, rhs))
        return a

    states = {"original": sampled, "projected": correct(diagonal, 2),
              "mesh_scaled": correct(diagonal/n**2, 2), "minimum_L2": correct(0., 1)}
    return d, diagonal, target, states


def response(n, radius):
    d, diag, target, states = modes(n, radius)
    length = math.hypot(*d)
    angle = math.acos(max(-1., min(1., math.fsum(x*k for x, k in zip(d, K))/(length*LENGTH))))
    # k_x=1 makes the n Cartesian phases equiprobable. The centre
    # shift sum(k)/2 is an integer for this wave.
    out = {}
    for key, a in states.items():
        error = subtract(target, curl(d, a))
        l1 = math.fsum(norm(physical(error, i/n)) for i in range(n))/(n*AMPLITUDE)
        out[key] = dict(L1_over_amplitude=l1, rms_over_amplitude=norm(error)/math.sqrt(2),
                        potential_ratio=norm(a)/norm(states["original"]))
    floor = abs(sum(x*b for x, b in zip(d, target)))/(length*math.sqrt(2))
    require(abs(out["minimum_L2"]["rms_over_amplitude"]-floor) < 1e-13, "longitudinal lower bound")
    return dict(n=n, radius=str(radius), samples=derivative(radius)[0], derivative=d, diagonal=diag,
                relative_wavenumber=length/(math.tau*LENGTH), angle_degrees=math.degrees(angle),
                longitudinal_rms_over_amplitude=floor, responses=out)
