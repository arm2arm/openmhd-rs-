"""An initial, ID-stable photometric prior on the two collisionless components."""
from dataclasses import dataclass, fields

import numpy as np
from scipy.special import ndtr, ndtri

METALS = np.array([.0001, .0004, .004, .008, .02, .05])
SOLAR = .02  # BC03 scale


@dataclass(frozen=True)
class Config:
    seed: int = 1701
    disc_age_gyr: float = 7.5  # central mean, before truncation
    disc_age_slope: float = -.50  # Gyr/kpc between 2 and 11 kpc
    disc_age_sigma: float = 2.5
    bulge_age_gyr: float = 9.5
    bulge_age_sigma: float = 2.
    disc_dex: float = -.08  # log10(Z/0.02) at 8 kpc
    disc_gradient: float = -.056  # dex/kpc between 5 and 15 kpc
    disc_scatter: float = .20
    bulge_dex: float = -.04  # central value
    bulge_gradient: float = -.06  # dex/kpc within 3.5 kpc
    bulge_scatter: float = .32
    profiles: bool = True
    gas_fraction: float = 1.  # fraction of young ionizing photons processed by H
    nebular_myr: float = 10.
    cloud_tau_v: float = .7
    cloud_myr: float = 10.
    cloud_slope: float = -1.3

    def __post_init__(self):
        if type(self.seed) is not int or not 0 <= self.seed < 2**64:
            raise ValueError("seed must be an unsigned 64-bit integer")
        if type(self.profiles) is not bool:
            raise ValueError("profiles must be a boolean")
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name not in ("seed", "profiles") and (
                    type(value) not in (int, float) or not np.isfinite(value)):
                raise ValueError(f"{f.name} must be finite")
        if min(self.disc_age_sigma, self.bulge_age_sigma, self.disc_scatter,
               self.bulge_scatter, self.nebular_myr, self.cloud_myr, self.cloud_tau_v) < 0:
            raise ValueError("negative scatter, lifetime or optical depth")
        if not 0 <= self.gas_fraction <= 1:
            raise ValueError("gas fraction must be in [0,1]")


def uniform(ids, seed, stream):
    """SplitMix64 finalizer on a keyed particle counter, then 52-bit midpoints."""
    x = np.asarray(ids, dtype=np.uint64) ^ np.uint64(seed)
    x = x + np.uint64((stream * 0x9E3779B97F4A7C15) % 2**64)
    x = (x ^ (x >> 30)) * np.uint64(0xBF58476D1CE4E5B9)
    x = (x ^ (x >> 27)) * np.uint64(0x94D049BB133111EB)
    x ^= x >> 31
    return ((x >> 12).astype(float) + .5) * 2.**-52


def draw(mean, sigma, lo, hi, u):
    """Inverse-CDF truncated Gaussian, returning also the unbounded tail count."""
    if sigma == 0:
        if np.any((mean < lo) | (mean > hi)):
            raise ValueError("zero-scatter mean outside support")
        return mean, 0
    a, b = ndtr((lo-mean)/sigma), ndtr((hi-mean)/sigma)
    if np.any(b <= a):
        raise ValueError("negligible probability inside profile bounds")
    p = a + (b-a)*u
    out = mean + sigma*ndtri(p)
    if not np.all(np.isfinite(out) & (out >= lo) & (out <= hi)):
        raise ValueError("profile bounds exceed numerical precision")
    return out, int(np.count_nonzero((u < a) | (u > b)))


def _get(frame, key):
    return getattr(frame, key) if hasattr(frame, key) else frame[key]


class Catalogue:
    """Assign model ages/Z in frame order without changing any input arrays."""
    def __init__(self, initial, frame, config):
        self.config = config
        self.t = float(_get(frame, "t"))
        if float(_get(initial, "t")) != 0 or not 0 <= self.t <= .5 + 1e-12:
            raise ValueError("expected initial and 0–500 Myr frames")
        for key in ("ids", "x", "mass", "born", "z", "tag"):
            value = np.asarray(_get(frame, key))
            if not np.isfinite(value).all():
                raise ValueError(f"nonfinite {key}")
            setattr(self, key, value)
        n = len(self.ids)
        if self.x.shape != (n, 3) or any(x.shape != (n,) for x in
                (self.ids, self.tag, self.mass, self.z, self.born)):
            raise ValueError("invalid stellar array shapes")
        ids0 = np.asarray(_get(initial, "ids"))
        for ids in (ids0, self.ids):
            if (ids.ndim != 1 or ids.dtype.kind not in "ui" or np.any(ids < 0)
                    or len(np.unique(ids)) != len(ids)):
                raise ValueError("expected unique nonnegative integer IDs")
        if not np.all(np.isin(self.tag, [1, 2, 3])) or np.any(self.mass <= 0):
            raise ValueError("invalid component or mass")
        old = self.tag != 3
        if np.any(self.born[old] != -1) or np.any(self.born[~old] < 0):
            raise ValueError("unexpected birth history")
        # Require the full initial realisation, including the bulge, even if reordered.
        i, j = np.argsort(ids0), np.flatnonzero(old)[np.argsort(self.ids[old])]
        for field in ("ids", "tag", "mass", "z", "born"):
            if not np.array_equal(np.asarray(_get(initial, field))[i], getattr(self, field)[j]):
                raise ValueError(f"old {field} changed")
        x0 = np.asarray(_get(initial, "x"), dtype=float)
        if x0.shape != (len(i), 3) or not np.isfinite(x0).all():
            raise ValueError("invalid initial coordinates")
        self.r0 = np.zeros(n)
        self.r0[j] = np.linalg.norm(x0[i, :2], axis=1)
        bulge = self.tag[j] == 2
        self.r0[j[bulge]] = np.linalg.norm(x0[i[bulge]], axis=1)
        self.z = self.z.astype(float, copy=True)
        self.age_gyr = self.t - self.born.astype(float)
        self.tails = {}
        for tag, name in ((1, "disc"), (2, "bulge")):
            use = self.tag == tag
            if config.profiles:
                self._profile(name, use)
            else:
                self.age_gyr[use] = self.t + (5. if tag == 1 else 10.)
        if np.any(self.age_gyr < -1e-12):
            raise ValueError("particle born after the requested time")
        if not np.all((self.z >= METALS[0]) & (self.z <= METALS[-1])):
            raise ValueError("stellar Z outside the BC03 grid")

    def _profile(self, name, use):
        c, r, ids = self.config, self.r0[use], self.ids[use]
        if name == "disc":
            age = c.disc_age_gyr + c.disc_age_slope * (np.clip(r, 2, 11) - 2)
            dex = c.disc_dex + c.disc_gradient * (np.clip(r, 5, 15) - 8)
            min_age, age_sigma, scatter = .01, c.disc_age_sigma, c.disc_scatter
        else:
            age = np.full_like(r, c.bulge_age_gyr)
            dex = c.bulge_dex + c.bulge_gradient * np.minimum(r, 3.5)
            min_age, age_sigma, scatter = 2., c.bulge_age_sigma, c.bulge_scatter
        a, n_age = draw(age, age_sigma, min_age, 13., uniform(ids, c.seed, 1))
        z, n_z = draw(dex, scatter, *np.log10(METALS[[0, -1]]/SOLAR),
                      uniform(ids, c.seed, 2))
        self.age_gyr[use] = self.t + a
        self.z[use] = np.clip(SOLAR * 10.**z, METALS[0], METALS[-1])  # roundoff only
        self.tails[name] = dict(age=n_age, metallicity=n_z)
