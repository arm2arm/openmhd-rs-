"""Independent periodic 4³ reference using explicit Fourier sums and box integrals."""
from functools import lru_cache
from itertools import product
from math import cos, floor, fsum, pi, sin, tau

N = 64
DX = 0.25
V = DX**3
AXES = range(3)
GAMMA = 5/3


def xyz(i):
    return i % 4, i//4 % 4, i//16


def node(x, y, z):
    return x % 4 + 4*(y % 4) + 16*(z % 4)


def shift(i, k, step):
    v = list(xyz(i))
    v[k] += step
    return node(*v)


def offset(i, j):
    return node(*(x-y for x, y in zip(xyz(i), xyz(j))))


def point(position):
    q = [x/DX for x in position]
    low = [floor(x) for x in q]
    t = [x-l for x, l in zip(q, low)]
    return {node(low[0]+a, low[1]+b, low[2]+c):
            (t[0] if a else 1-t[0])*(t[1] if b else 1-t[1])*(t[2] if c else 1-t[2])
            for a, b, c in product(range(2), repeat=3)}


@lru_cache(maxsize=16)
def boxes(displacement):
    # Analytic integrals of the 1D tent over one translated cell.
    q = displacement/DX
    if not 0 <= q < 1:
        raise ValueError("outside the registered translation")
    w = (.5*(1-q)**2, .5+q-q*q, .5*q*q)
    return [{node(i+a, j+b, k+c): w[a]*.25 for a, b, c in product(range(3), range(2), range(2))}
            for i, j, k in map(xyz, range(N))]


def kernel(delta):
    entries = []
    for mode in product((0, 1, 2, -1), repeat=3):
        q = sum(x*x for x in mode)
        if q:
            phase = tau/4*sum(m*x for m, x in zip(mode, xyz(delta)))
            value = -4*pi/(tau*tau*q)
            entries.append([value*cos(phase)] +
                           [0. if m == 2 else tau*m*value*sin(phase) for m in mode])
    return tuple(map(fsum, zip(*entries)))


GREEN = list(map(kernel, range(N)))
MATRIX = [[[GREEN[offset(i, j)][k] for j in range(N)] for i in range(N)] for k in range(4)]


def deposit(rows, weights):
    grid = [0.]*N
    for row, m in zip(rows, weights, strict=True):
        for i, w in row.items():
            grid[i] += m*w
    return grid


def gather(row, grid):
    return fsum(w*grid[i] for i, w in row.items())


def field(grid, k=0):
    return [fsum(x*y for x, y in zip(row, grid)) for row in MATRIX[k]]


def acceleration(rows, grid):
    values = [field(grid, k) for k in (1, 2, 3)]
    return [[gather(row, axis) for axis in values] for row in rows]


def diagonal(rows, masses):
    return .5*fsum(m*m*x*y*GREEN[offset(i, j)][0]
                   for m, row in zip(masses, rows, strict=True)
                   for i, x in row.items() for j, y in row.items())


def interp(u, i, k, rule):
    # At the positive face of i, the mean of the two centered linear
    # extrapolations uses coefficients (-1, 5, 5, -1)/8.
    j = shift(i, k, 1)
    if rule == "linear":
        return (5*(u[i]+u[j])-u[shift(i, k, -1)]-u[shift(i, k, 2)])/8
    return (u[i]+u[j])/2


def derivative(u, k, rule):
    face = [interp(u, i, k, rule) for i in range(N)]
    return [(v-face[shift(i, k, -1)])/DX for i, v in enumerate(face)]


def solve(gas, dm, displacement, rule):
    w = boxes(displacement)
    p = [point(x[1:4]) for x in dm]
    mg, md = [x[0] for x in gas], [x[0] for x in dm]
    g, d = deposit(w, mg), deposit(p, md)
    pg, pd = field(g), field(d)
    energies = dict(gg=.5*fsum(x*y for x, y in zip(g, pg)),
                    gd=fsum(x*y for x, y in zip(g, pd)),
                    dd=.5*fsum(x*y for x, y in zip(d, pd))-diagonal(p, md))
    forces = dict(gg=acceleration(w, g), dd=acceleration(p, d))
    if rule == "spectral":
        forces.update(gd=acceleration(w, d), dg=acceleration(p, g))
    else:
        # The regular periodic operators are circulant and skew.
        # Apply the derivative to the particle potential for gas, and
        # to gas masses before the scalar convolution for the reaction.
        phi = [gather(row, pd) for row in w]
        forces["gd"] = list(zip(*[[-x for x in derivative(phi, k, rule)] for k in AXES]))
        q = [field(deposit(w, derivative(mg, k, rule))) for k in AXES]
        forces["dg"] = [[-gather(row, x) for x in q] for row in p]
    return dict(gas=gas, dm=dm, w=w, p=p, pg=pg, pd=pd, u=energies, a=forces)
