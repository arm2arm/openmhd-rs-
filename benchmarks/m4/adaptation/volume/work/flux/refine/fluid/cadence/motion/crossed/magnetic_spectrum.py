"""Reconstruct the native uniform-grid curl in Fourier space, independently."""
from functools import lru_cache
from itertools import product

import numpy as np

from induction import MEAN, maximum, near
from moving import require

AXES = (0, 1, 2)


def faces():
    """Map two Manhattan rings of point samples to six fitted face means."""
    # The central sample is absent. Scale distances by one cell width.
    points = np.array([d for d in product(range(-2, 3), repeat=3)
                       if 0 < sum(map(abs, d)) <= 2])
    x, y, z = points.T
    design = np.stack((np.ones(len(x)), x, y, z, x*x/2, y*y/2, z*z/2,
                       x*y, x*z, y*z), axis=1)
    target = np.zeros((3, 2, 10))
    target[:, :, 0] = 1.
    target[:, :, 4:7] = 1/24  # mean of tangent coordinate squared, divided by two
    for axis in AXES:
        target[axis, :, 1+axis] = [.5, -.5]
        target[axis, :, 4+axis] = 1/8
    root = 1/np.sqrt(np.linalg.norm(points, axis=1))
    coef, _, rank, _ = np.linalg.lstsq(design.T*root, target.reshape(6, 10).T, rcond=None)
    require(rank == 10, "singular fit")
    weights = (coef.T*root).reshape(3, 2, -1)
    near(weights@design, target, "face polynomial moments")
    return points, weights


@lru_cache(maxsize=3)
def symbols(side):
    """The Stokes derivative and centered difference are different multipliers."""
    require(side in (8, 16, 32), "unsupported cube")
    modes = np.rint(np.fft.fftfreq(side)*side).astype(int)
    k = np.stack(np.meshgrid(modes, modes, modes, indexing="ij")[::-1], axis=-1)
    theta = k*(2*np.pi/side)
    samples, weights = faces()
    phase = np.exp(1j*(theta@samples.T))
    plus = phase @ weights[:, 0].T
    minus = phase @ weights[:, 1].T
    # Positive face integrates half of each incident fit. Translate
    # that *same* face back one cell before subtracting and dividing by h.
    front = .5*(plus+np.exp(1j*theta)*minus)
    stokes = side*(1.-np.exp(-1j*theta))*front
    near(stokes.real, 0., "antisymmetric derivative")
    centered = 1j*side*np.sin(theta)
    return stokes, centered, np.abs(k).max(axis=-1)


def spectrum(a, b, reported):
    """Compare field and both linear divergence rows on fixed regular cubes."""
    n = len(a)
    require(a.shape == b.shape == reported.shape == (n, n, n, 3), "fixed cube dimensions")
    stokes, centered, shell = symbols(n)
    amplitudes = np.fft.fftn(a, axes=AXES, norm="forward")
    field = np.cross(stokes, amplitudes)
    values = np.fft.ifftn(field, axes=AXES, norm="forward")
    field_error = near(values, b-MEAN, "Stokes symbol")
    # D_centred . (D_Stokes x A) predicts the observed nonzero residual.
    div = np.sum(centered*field, axis=-1)
    residual = np.fft.ifftn(div, axes=AXES, norm="forward")
    div_error = near(residual[..., None], reported[..., :2], "cell and mean symbols")
    compatible = np.sum(centered*np.cross(centered, amplitudes), axis=-1)
    near(compatible, 0., "commuting control")
    energy = np.abs(div)**2
    rms = np.sqrt(energy.sum())
    near(rms, np.sqrt(np.mean(reported[..., 0]**2)), "Parseval")
    # These are RMS contributions. Their squares add across disjoint bands.
    shells = np.sqrt(np.bincount(shell.ravel(), weights=energy.ravel(), minlength=n//2+1))
    return dict(field_error=field_error, linear_error=div_error,
                rms=float(rms), shells=shells.tolist(),
                low=float(np.linalg.norm(shells[:3])),
                short=float(np.linalg.norm(shells[n//4:])),
                compatible_max=maximum(compatible))
