"""Flux-conserving finite-pixel projection and independent coadded CCD noise."""
from dataclasses import dataclass

import numpy as np
from scipy.sparse import csr_matrix
from scipy.special import ndtr

from response import DARK, READ, SCALE, SKY


def projection_axis(n_source, n_target, ratio, offset, sigma):
    """Integrate a Gaussian between finite input and output bins.

    All lengths are in detector pixels. Ratio is source pitch / detector pitch.
    Return weights in detector pixels, i.e. a constant profile maps to itself
    away from the zero-extended input boundary. Sigma=0 gives geometric overlaps.
    """
    centres = np.arange(n_target) - (n_target - 1) / 2 + offset
    source = (np.arange(n_source) - (n_source - 1) / 2) * ratio
    limit = (ratio + 1) / 2 + 8 * sigma
    starts = np.searchsorted(source, centres - limit)
    stops = np.searchsorted(source, centres + limit, side="right")
    ptr = np.r_[0, np.cumsum(stops - starts)]
    rows = np.repeat(np.arange(n_target), stops - starts)
    cols = starts[rows] + np.arange(ptr[-1]) - ptr[rows]
    # Reflect to the negative half-line to avoid subtracting large linear terms.
    delta = -np.abs(centres[rows] - source[cols])

    def primitive(x):
        if sigma == 0:
            return np.maximum(x, 0)
        z = x / sigma
        return x * ndtr(z) + sigma * np.exp(-0.5 * z**2) / np.sqrt(2 * np.pi)

    def integral(x):
        return primitive(x + ratio / 2) - primitive(x - ratio / 2)

    values = integral(delta + 0.5) - integral(delta - 0.5)
    return csr_matrix((np.maximum(values, 0), cols, ptr), shape=(n_target, n_source))


@dataclass(frozen=True)
class Field:
    mpc: float
    nx: int
    ny: int
    centre: tuple = (0., 0.)  # kpc, positive right and up

    @property
    def pitch(self):
        return self.mpc * 1000 * np.deg2rad(SCALE / 3600)

    def validate(self, shape, spacing):
        if not (np.isfinite([self.mpc, spacing, *self.centre]).all()
                and self.mpc > 0 and spacing > 0):
            raise ValueError("invalid distance, input scale or field centre")
        if not (0 < self.nx <= 4096 and 0 < self.ny <= 2051):
            raise ValueError("select a cutout within one 4096 x 2051 UVIS chip")
        extent = self.pitch * np.array([self.nx, self.ny]) + 2 * np.abs(self.centre)
        if np.any(extent > np.array(shape[:2][::-1]) * spacing * (1 + 1e-12)):
            raise ValueError("requested field extends beyond the source map")

    def project(self, image, spacing, profile=((0., 1.),)):
        """Rows increase down the input and output. Return integrated Lnu per pixel."""
        self.validate(image.shape, spacing)
        ny, nx = image.shape
        ratio = spacing / self.pitch
        out = np.zeros((self.ny, self.nx), dtype=float)
        plane = np.ascontiguousarray(image, dtype=float)
        for sigma, fraction in profile:
            x = projection_axis(nx, self.nx, ratio, self.centre[0] / self.pitch, sigma)
            y = projection_axis(ny, self.ny, ratio, -self.centre[1] / self.pitch, sigma)
            # Apply the same mixture component on both axes before summing.
            out += fraction * (x @ np.ascontiguousarray((y @ plane).T)).T
        return out * self.pitch**2


@dataclass(frozen=True)
class Exposure:
    seconds: float = 600.
    reads: int = 4
    sky: tuple = SKY
    dark: float = DARK
    read_noise: float = READ
    seed: int = 20261227

    def __post_init__(self):
        values = (*self.sky, self.dark, self.read_noise, self.seconds)
        if (len(self.sky) != 3 or not np.isfinite(values).all() or min(values) < 0
                or self.seconds <= 0 or self.reads < 1 or not 0 <= self.seed < 2**63):
            raise ValueError("invalid exposure, noise or seed")

    @property
    def total(self):
        return self.reads * self.seconds

    def observe(self, rate, channel):
        """Expected source, sky/dark-subtracted coadd and its variance in electron units."""
        rng = np.random.Generator(np.random.PCG64([self.seed, channel]))
        model = rate * self.total
        background = (self.sky[channel] + self.dark) * self.total
        mu = model + background
        read_var = self.reads * self.read_noise**2
        noisy = rng.poisson(mu) - background + rng.normal(0, np.sqrt(read_var), mu.shape)
        return model, noisy, mu + read_var
