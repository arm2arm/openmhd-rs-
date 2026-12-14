"""Independent periodic box integrals and Fourier replay for aligned Cartesian waves.

All 3-D arrays are indexed z, y, x. Cartesian vectors have components x, y, z.
The x coordinate varies fastest in both native catalogues.
"""
from functools import lru_cache
from itertools import product
from math import pi, tau

import numpy as np


def require(ok, label):
    if not ok:
        raise ValueError(label)


def plane(values, k, offset):
    return np.roll(values, -offset, axis=2-k)


def interpolate(u, k, rule):
    pair = u+plane(u, k, 1)
    if rule == "linear":
        return (5*pair-plane(u, k, -1)-plane(u, k, 2))/8
    return pair/2


def difference(u, k, rule):
    f = interpolate(u, k, rule)
    return (f-plane(f, k, -1))*len(u)


def coordinate(n):
    return np.indices((n, n, n))[::-1].reshape(3, -1).T/n


def point_weights(x, m):
    # Compute each of the eight corners in the lifted particle image.
    grid = m*x
    base = np.floor(grid).astype(np.int64)
    frac = grid-base
    offsets = np.array(list(product((0, 1), repeat=3)))
    w = np.where(offsets[None, :, :], frac[:, None, :], 1-frac[:, None, :]).prod(axis=2)
    indices = ((base[:, None, :]+offsets) % m)[:, :, ::-1]
    return tuple(np.moveaxis(indices, 2, 0)), w


class Points:
    def __init__(self, x, m):
        self.index, self.weights = point_weights(x, m)
        self.m = m

    def deposit(self, mass):
        result = np.zeros((self.m,)*3)
        np.add.at(result, self.index, self.weights*mass[:, None])
        return result

    def gather(self, potential):
        return (potential[self.index]*self.weights).sum(axis=1)

    def diagonal(self, kernel, mass):
        # Remove every particle's own CIC cloud, including distinct corners.
        delta = tuple((d[:, :, None]-d[:, None, :]) % self.m for d in self.index)
        terms = kernel[delta]*self.weights[:, :, None]*self.weights[:, None, :]
        return .5*np.dot(mass**2, terms.sum(axis=(1, 2)))


def interval_weights(n, m, displacement):
    """Integrate all linear basis functions over each cell, splitting at every knot."""
    width = m//n
    require(m % n == 0 and 0 <= displacement*m < 1, "unsupported grid or shift")
    result = np.zeros((n, m))
    for i in range(n):
        low = width*i+m*displacement
        high = low+width
        for j in range(i*width, (i+1)*width+1):
            a, b = max(low, j), min(high, j+1)
            if b > a:
                t = (a+b)/2-j
                result[i, j % m] += (b-a)*(1-t)/width
                result[i, (j+1) % m] += (b-a)*t/width
    return result


class Boxes:
    def __init__(self, n, m, d):
        self.n, self.m, self.d = n, m, d
        self.x = interval_weights(n, m, d)
        self.yz = interval_weights(n, m, 0.)

    def gather(self, grid):
        return np.einsum("ak,bj,ci,kji->abc", self.yz, self.yz, self.x, grid, optimize=True)

    def deposit(self, cells):
        return np.einsum("ak,bj,ci,abc->kji", self.yz, self.yz, self.x, cells, optimize=True)

    def slab(self, grid, end):
        """Average on swept positive-x faces using sub-brick midpoint quadrature."""
        require(self.d <= end < 1/self.m, "slab crosses a normal knot")
        # No break in x. Split y and z at force nodes independently of the
        # cell integrals above. A trilinear function is exact at each midpoint.
        x = np.arange(1, self.n+1)*(self.m//self.n)
        t = self.m*(self.d+end)/2
        front = (1-t)*grid[:, :, x % self.m]+t*grid[:, :, (x+1) % self.m]
        mid = (front+np.roll(front, -1, axis=0))/2
        mid = (mid+np.roll(mid, -1, axis=1))/2
        r = self.m//self.n
        return mid.reshape(self.n, r, self.n, r, self.n).mean(axis=(1, 3))


class Fourier:
    def __init__(self, m):
        self.m = m
        omega = tau*np.fft.fftfreq(m, d=1/m)
        k2 = sum(v*v for v in np.ix_(omega, omega, omega))
        k2[0, 0, 0] = 1.
        self.green = -4*pi*m**3/k2
        self.green[0, 0, 0] = 0.
        self.kernel = np.fft.ifftn(self.green).real
        omega[m//2] = 0.  # odd derivative on the even mesh
        self.wave = np.ix_(omega, omega, omega)[::-1]

    def potential(self, mass):
        return np.fft.ifftn(self.green*np.fft.fftn(mass)).real

    def acceleration(self, phi, target):
        coeff = np.fft.fftn(phi)
        return np.column_stack([target.gather(np.fft.ifftn(-1j*k*coeff).real).ravel()
                                for k in self.wave])


@lru_cache(maxsize=3)
def fourier(m):
    return Fourier(m)


def solve(gas, dm, n, m, d, rule):
    box, pts, pm = Boxes(n, m, d), Points(dm[:, 1:4], m), fourier(m)
    mass = gas[:, 0].reshape((n,)*3)
    g, p = box.deposit(mass), pts.deposit(dm[:, 0])
    pg, pd = pm.potential(g), pm.potential(p)
    u = dict(gg=.5*np.sum(g*pg), gd=np.sum(g*pd),
             dd=.5*np.sum(p*pd)-pts.diagonal(pm.kernel, dm[:, 0]))
    gg, dd = pm.acceleration(pg, box), pm.acceleration(pd, pts)
    phi = box.gather(pd)
    if rule == "spectral":
        gd, dg = pm.acceleration(pd, box), pm.acceleration(pg, pts)
    else:
        # The regular periodic difference is skew. Its reaction is obtained
        # by acting on gas mass before deposition and convolution.
        gd = np.column_stack([-difference(phi, k, rule).ravel() for k in range(3)])
        dg = np.column_stack([-pts.gather(pm.potential(box.deposit(difference(mass, k, rule))))
                              for k in range(3)])
    return dict(gas=gas, dm=dm, box=box, pts=pts, pg=pg, pd=pd, phi=phi,
                a=dict(gg=gg, gd=gd, dg=dg, dd=dd), u=u)


def slab_work(a, b, dt, speed, rule):
    box = a["box"]
    avg = (a["pd"]+b["pd"])/2
    slab = box.slab(avg, b["box"].d)
    center = (box.gather(avg)+b["box"].gather(avg))/2
    rho = ((a["gas"][:, 0]+b["gas"][:, 0])/2*box.n**3).reshape(center.shape)
    q = dt*speed/box.n**2*(rho-plane(rho, 0, 1))
    return np.sum(q*slab), np.sum(q*(slab-interpolate(center, 0, rule)))
