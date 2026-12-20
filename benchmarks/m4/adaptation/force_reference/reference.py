"""Direct, periodic Fourier acceleration of uniform gas cells and point masses."""
from functools import lru_cache
from itertools import product
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from live_initial import polyhedron
from verify_owners import require

TOL = 1e-10
TAU = 2*np.pi


def near(value, expected, label, tol=TOL):
    error = float(np.max(np.abs(value-expected)))
    require(np.isfinite(error) and error <= tol, label)
    return error


def half_modes(side):
    """Just one of each conjugate pair strictly below Nyquist."""
    limit = (side-1)//2
    modes = [k for k in product(range(-limit, limit+1), repeat=3) if k > (0, 0, 0)]
    return np.array(modes)


@lru_cache(maxsize=4)
def quadrature(order):
    x, w = np.polynomial.legendre.leggauss(order)
    return (x+1)/2, w/2


def triangles(faces):
    """Orient the fan outwards about the cell's generator, inside each cell."""
    fan = [(p[0], b, c) for p in faces for b, c in zip(p[1:], p[2:])]
    a, b, c = np.array(fan).transpose(1, 0, 2)
    normals = np.cross(b-a, c-a)
    normals *= np.sign((a*normals).sum(axis=1, keepdims=True))
    near(normals.sum(axis=0), 0., "open polyhedron")
    volume = (normals*a).sum()/6
    require(volume > 0, "empty cell")
    # Integrate each coordinate by tetrahedra and independently via its
    # primitive x_i²/2 on the boundary. All positions are generator-relative.
    first = ((a+b+c)*(normals*a).sum(axis=1, keepdims=True)).sum(axis=0)/24
    surface = ((a*a+b*b+c*c+a*b+a*c+b*c)*normals).sum(axis=0)/24
    near(first, surface, "first moment")
    return volume, a, b-a, c-a, normals


def transform(cell, k, order):
    """Integrate exp(2π i k·r) in a generator-relative cell by the divergence theorem."""
    vol, a, ab, ac, normals = cell
    # The vector primitive is k exp(2π i k·r) / (2π i |k|²).
    k2 = (k*k).sum(axis=1)
    require(np.all(k2 > 0), "zero mode")
    ua, ub, uc = a@k.T, ab@k.T, ac@k.T
    result = np.zeros_like(ua, dtype=complex)
    # Triangle coordinates are (u,v) with v in [0,1-u]. Integrate v
    # analytically using the sinc limit, u with Gauss-Legendre quadrature.
    for u, weight in zip(*quadrature(order)):
        width = 1-u
        phase = ua+u*ub+.5*width*uc
        result += weight*width*np.exp(1j*TAU*phase)*np.sinc(width*uc)
    return ((normals@k.T)*result).sum(axis=0)/(1j*TAU*k2*vol)


def continuum(sites, volumes, points, k):
    xyz = list(map(tuple, sites))
    require(len(set(xyz)) == len(xyz), "duplicate gas generator")
    rows = []
    error = 0.
    # Increase the quadrature order for the widest interior band.
    orders = (24, 36) if np.abs(k).max() > 3 else (14, 22)
    for site, v in zip(xyz, volumes, strict=True):
        cell = triangles(polyhedron(site, xyz))
        near(cell[0], v, "Voronoi volume")
        low, high = (transform(cell, k, order) for order in orders)
        error = max(error, near(low, high, "unresolved Fourier quadrature"))
        rows.append(high*np.exp(1j*TAU*(k@site)))
    gas = np.array(rows)
    near(volumes@gas, 0., "uniform gas cancellation")
    return np.vstack((gas, np.exp(1j*TAU*(points@k.T)))), error


def acceleration(k, rows, masses, gas_count):
    """Conjugate scatter and adjoint gather, with both signs of each mode."""
    require(rows.shape == (len(masses), len(k)), "Fourier rows")
    require(0 < gas_count < len(masses), "missing species")
    multipliers = 2j*k/(k*k).sum(axis=1, keepdims=True)
    by_source = []
    for sl in (slice(None, gas_count), slice(gas_count, None)):
        density = masses[sl]@rows[sl].conj()
        by_source.append(2*(rows@(density[:, None]*multipliers)).real)
    total = sum(by_source)
    near(masses@total, 0., "band momentum")
    return np.stack([*by_source, total])


def particle_cic(points, side):
    rows = np.zeros((len(points), side**3))
    base = np.floor(points*side).astype(int)
    offset = points*side-base
    for bit in product((0, 1), repeat=3):
        mass = np.where(bit, offset, 1-offset).prod(axis=1)
        cols = ((base+bit) % side) @ [1, side, side**2]
        rows[np.arange(len(points)), cols] += mass
    near(rows.sum(axis=1), 1., "point assignment")
    return rows


def grid(rows, masses, side, k):
    """Recover the native force with the axis-wise Nyquist convention."""
    m = (masses@rows).reshape((side,)*3)
    modes = np.rint(np.fft.fftfreq(side)*side)
    xyz = np.stack(np.meshgrid(modes, modes, modes, indexing="ij")[::-1], axis=-1)
    denominator = (xyz*xyz).sum(axis=-1)
    denominator[0, 0, 0] = 1
    xyz[np.abs(xyz) == side//2] = 0
    field = 2j*(np.fft.fftn(m)/denominator)[..., None]*xyz
    real = np.fft.ifftn(field, axes=(0, 1, 2), norm="forward")
    near(real.imag, 0., "real grid acceleration")
    full = rows@real.real.reshape(-1, 3)
    near(masses@full, 0., "mesh momentum")
    # A row's FFT at -k is the direct transform with the positive sign.
    array = rows.reshape((len(masses), side, side, side))
    spectrum = np.fft.fftn(array, axes=(1, 2, 3))
    x, y, z = (-k).T
    return full, spectrum[:, z, y, x]
