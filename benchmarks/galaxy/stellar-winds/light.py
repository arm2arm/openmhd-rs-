#!/usr/bin/env python3
"""Photon-weighted HST colours of elementary stellar populations. See README.md."""
from hashlib import sha256
from pathlib import Path
import gzip
import struct
import tarfile
import zipfile

import numpy as np
from scipy.interpolate import RegularGridInterpolator

from measure import KPC_KM, SECONDS_PER_YEAR

UVIS = "573fa11667da5501801d2d4cd92f3a7686e8069b4a37bd8c80acc759dc792e8e"
BC03 = "d7b51afa4749591d23bb7af0cfb08acc042ed1523661581d0cffa01c603dcd7b"
BANDS = ("f555w", "f438w", "f336w")  # red, green, blue
Z_GRID = (.008, .02, .05)
C = 2.99792458e18  # Angstrom/s
GYR = KPC_KM / SECONDS_PER_YEAR / 1e9


def integrate(values, wave):
    return ((values[..., 1:] + values[..., :-1]) * (.5 * np.diff(wave))).sum(axis=-1)


def spectra(archive, code, z):
    """BC03 Padova 1994, Chabrier IMF, high-resolution ASCII SSP records."""
    name = f"./bc03/models/Padova1994/chabrier/bc2003_hr_m{code}_chab_ssp"
    lines = gzip.decompress(archive.extractfile(name + ".ised_ASCII.gz").read()).splitlines()
    dates = np.fromstring(b" ".join(lines[:37]), sep=" ")
    if dates[0] != 221 or dates[1] != 0 or float(lines[39].split(b"Z=")[1]) != z:
        raise ValueError(f"{name}: unexpected model")
    values = np.fromstring(b" ".join(lines[42:]), sep=" ")
    pos = 0

    def vector():
        nonlocal pos
        n = int(values[pos])
        v = values[pos+1:pos+n+1]
        pos += n + 1
        return v

    wave = vector()
    spectra = []
    for _ in dates[1:]:
        spectra.append(vector())
        vector()  # auxiliary record
    flux = np.array(spectra)
    if flux.shape != (221, 6900) or not np.all(np.diff(wave) > 0):
        raise ValueError(f"{name}: spectral grid")
    mass = np.loadtxt(archive.extractfile(name + ".4color"))
    np.testing.assert_allclose(np.log10(dates[2:]), mass[:, 0], rtol=0, atol=1e-6)
    # BC03 spectra are per initial mass. Normalize by the surviving mass
    # because the simulation assigns locked mass to each star particle.
    return dates[2:], wave, flux[1:] / mass[:, 6, None]


def bands(wave, filters):
    # For a photon counter, <L_nu> = int L_lambda T lambda dl / (c int T dl/l).
    # Quadrature on the union of the model and throughput wavelengths.
    result = []
    for band in BANDS:
        with filters.open(f"wfc3_uvis2_{band}.txt") as f:
            w, t = np.loadtxt(f).T
        grid = np.union1d(w, wave[(wave > w[0]) & (wave < w[-1])])
        t = np.interp(grid, w, t)
        denom = integrate(t/grid, grid)
        pivot = np.sqrt(integrate(t*grid, grid)/denom)
        print(f"{band.upper()} pivot {pivot/10:.2f} nm")
        # Transfer trapezoidal weights back to adjacent model samples.
        weights = .5 * (np.r_[0, np.diff(grid)] + np.r_[np.diff(grid), 0])
        weights *= grid*t/(C*denom)
        hi = np.searchsorted(wave, grid)
        frac = (grid-wave[hi-1])/(wave[hi]-wave[hi-1])
        a = np.zeros_like(wave)
        np.add.at(a, hi, weights*frac)
        np.add.at(a, hi-1, weights*(1-frac))
        result.append(a)
    response = np.stack(result, axis=1)
    np.testing.assert_allclose((C/wave**2) @ response, 1, atol=2e-4, rtol=0)
    return response


def model(directory):
    """Build the log age × log Z interpolation. Do not fetch or execute code."""
    s, t = directory / "bc03.tar.gz", directory / "UVIS.zip"
    if sha256(s.read_bytes()).hexdigest() != BC03 or sha256(t.read_bytes()).hexdigest() != UVIS:
        raise ValueError("the BC03 or UVIS archive differs from the reference")
    grid = []
    with tarfile.open(s) as archive, zipfile.ZipFile(t) as filters:
        for i, z in enumerate(Z_GRID):
            time, wave, sed = spectra(archive, 52+i*10, z)
            if i == 0:
                ages, wavelength = time, wave
                response = bands(wave, filters)
            np.testing.assert_array_equal(wave, wavelength)
            np.testing.assert_array_equal(time, ages)
            grid.append(sed @ response)
    grid = np.array(grid)
    if not (np.all(grid > 0) and np.isfinite(grid).all()):
        raise ValueError("invalid SSP luminosity")
    interp = RegularGridInterpolator((np.log(Z_GRID), np.log(ages)), np.log(grid))

    def luminosity(age_gyr, metals, mass):
        if not (np.all(age_gyr >= -1e-7) and np.all(mass > 0)):
            raise ValueError("invalid ages or masses")
        age = np.maximum(ages[0], age_gyr*1e9)
        return mass[:, None]*np.exp(interp((np.log(metals), np.log(age))))
    return luminosity


def catalogue(path):
    """Read stellar abundances and the old bulge from the sealed f64 restart."""
    raw = path.read_bytes()
    if raw[:8] not in (b"galaxy06", b"galaxy07") or sha256(raw[:-32]).digest() != raw[-32:]:
        raise ValueError(f"{path}: unsupported or damaged checkpoint")
    i = 42 + struct.unpack_from("<Q", raw, 41*8)[0]*13
    n = struct.unpack_from("<Q", raw, i*8)[0]
    time = struct.unpack_from("<d", raw, 11*8)[0] * GYR
    bodies = np.frombuffer(raw, "<f8", count=n*11, offset=(i+1)*8).reshape(n, 11)
    kind = bodies[:, 1].view("<u8")
    keep = (kind >= 1) & (kind <= 3)
    p = bodies[keep]
    tag = kind[keep]
    m = p[:, 2]*1.e10
    z = p[:, 3]/p[:, 2]
    born = np.where(tag == 3, p[:, 4]*GYR, -1.)
    bulge = tag == 2
    counts = (np.count_nonzero(bulge), np.count_nonzero(tag == 1))
    if counts not in ((25000, 80000), (125000, 400000)):
        raise ValueError(f"{path}: unexpected realisation")
    center = np.average(p[bulge, 5:8], axis=0, weights=m[bulge])
    return time, tag, p[:, 5:8]-center, m, z, born


class Disc:
    """Galaxies here only append stars. Check that correspondence in each frame."""
    def __init__(self, path, luminosity):
        self.end, self.tag, self.x, self.mass, self.z, self.born = catalogue(path)
        self.light = luminosity
        self.disc = np.flatnonzero(self.tag != 2)

    def at(self, time, star, bulge=False):
        i = self.disc[:len(star)]
        np.testing.assert_array_equal(self.mass[i].astype("<f4"), star[:, 3])
        np.testing.assert_array_equal(self.born[i].astype("<f4"), star[:, 4])
        if abs(time-self.end) < 1.e-10:
            np.testing.assert_allclose(self.x[i], star[:, :3], rtol=2e-7, atol=2e-9)
        if bulge:
            if abs(time-self.end) > 1.e-10:
                raise ValueError("bulge coordinates are only saved at the checkpoint")
            i = np.arange(len(self.tag))
            x = self.x
        else:
            x = star[:, :3]
        ages = np.where(self.tag[i] == 3, time - self.born[i],
                        time + np.where(self.tag[i] == 2, 10., 5.))
        return x, self.light(ages, self.z[i], self.mass[i])


if __name__ == "__main__":
    import sys
    luminosity = model(Path(sys.argv[1]))
    for age in [.001, .01, .1, 1., 5., 10.]:
        lv, lb, lu = luminosity(np.array([age]), np.array([.01]), np.ones(1))[0]
        print(f"{age:g} Gyr   V {lv:.5g}   U−B {-2.5*np.log10(lu/lb):+.3f}   B−V {-2.5*np.log10(lb/lv):+.3f}")
