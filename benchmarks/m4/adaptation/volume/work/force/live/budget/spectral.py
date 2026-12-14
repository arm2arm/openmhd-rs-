"""Independent 8³ real periodic PM audit using the standard library only."""
import cmath
from itertools import product
from math import floor, fsum, tau


def node(x, y, z):
    return x % 8 + 8*(y % 8) + 64*(z % 8)


def xyz(i):
    return (i % 8, i//8 % 8, i//64)


def points(p):
    u = [8*x for x in p]
    left = list(map(floor, u))
    t = [x-i for x, i in zip(u, left)]
    return {node(left[0]+i, left[1]+j, left[2]+k):
            (t[0] if i else 1-t[0])*(t[1] if j else 1-t[1])*(t[2] if k else 1-t[2])
            for i, j, k in product(range(2), repeat=3)}


def deposit(rows, masses):
    grid = [0.]*512
    for row, m in zip(rows, masses, strict=True):
        for i, w in row.items():
            grid[i] += m*w
    return grid


def gather(row, grid):
    return fsum(w*grid[i] for i, w in row.items())


# Radix two, bit-reversed input. Both directions are unnormalized.
ROOTS = {sign: [cmath.exp(sign*1j*tau*k/8) for k in range(4)] for sign in (-1, 1)}
LINES = [[base+k*stride for k in range(8)]
         for stride in (1, 8, 64) for base in range(512) if base//stride % 8 == 0]


def transform(data, sign):
    z = list(data)
    for indices in LINES:
        a = [z[indices[k]] for k in (0, 4, 2, 6, 1, 5, 3, 7)]
        for half in (1, 2, 4):
            for start in range(0, 8, 2*half):
                for i in range(half):
                    lo = start+i
                    b = ROOTS[sign][i*4//half]*a[lo+half]
                    a[lo], a[lo+half] = a[lo]+b, a[lo]-b
        for i, v in zip(indices, a):
            z[i] = v
    return z


def wave(i):
    return tuple(tau*(k if k < 4 else k-8) for k in xyz(i))


WAVE = [wave(i) for i in range(512)]
KERNEL = [0.] + [-2*tau/fsum(x*x for x in k) for k in WAVE[1:]]
GREEN = [v.real for v in transform(KERNEL, 1)]


def solve(mass):
    freq = [x*g for x, g in zip(transform(mass, -1), KERNEL)]
    phi = [v.real for v in transform(freq, 1)]
    acceleration = []
    for axis in range(3):
        diff = [0 if xyz(i)[axis] == 4 else -1j*WAVE[i][axis]*v
                for i, v in enumerate(freq)]
        acceleration.append([v.real for v in transform(diff, 1)])
    return phi, acceleration


def diagonal(rows, masses):
    def kernel(i, j):
        return GREEN[node(*(x-y for x, y in zip(xyz(i), xyz(j))))]
    return .5*fsum(m*m*a*b*kernel(i, j) for row, m in zip(rows, masses, strict=True)
                   for i, a in row.items() for j, b in row.items())
