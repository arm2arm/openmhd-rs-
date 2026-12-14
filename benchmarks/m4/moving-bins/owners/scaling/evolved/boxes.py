"""Integrate the oblique harmonic and reconstruct three divergences on moving boxes."""
from math import sqrt, tau

import numpy as np


GUIDE = np.array([1., 2., 3.])/sqrt(14)
POLAR = np.array([[2., -1., 0.], [3., 6., -5.]])/np.sqrt([[5.], [70.]])
BOOST = np.array([1., -.5, .25])
AXES = (2, 1, 0)  # z, y, x storage, x, y, z components


def boxes(n, t):
    """Unwrapped positions, centers and widths in the unboosted frame."""
    sites = (np.arange(n)+.5)/n
    result = []
    for axis, speed in zip(AXES, (.06, .05, .04), strict=True):
        x = sites + t*speed*np.sin(tau*sites)
        right = .5*(x + np.r_[x[1:], x[0]+1.])
        left = np.r_[right[-1]-1., right[:-1]]
        if not (right > left).all():
            raise ValueError("crossed sites")
        shape = [1]*3
        shape[axis] = n
        result.append([a.reshape(shape) for a in (x, .5*(left+right), right-left)])
    return tuple(np.stack(np.broadcast_arrays(*group), axis=-1)
                 for group in zip(*result, strict=True))


def harmonic(centers, widths, t):
    k = np.array([1, 2, 3])
    phase = tau*(centers @ k+sqrt(14)*t)
    attenuation = np.prod(np.sinc(k*widths), axis=-1)
    return GUIDE+.1*attenuation[..., None]*(np.stack([np.sin(phase), np.cos(phase)], axis=-1) @ POLAR)


def divergence(field, widths):
    """Return the LS trace, arithmetic face sum and limited face sum per volume."""
    shape = field.shape[:-1]
    normal = np.zeros((*shape, 4, 4))
    rhs = np.zeros((*shape, 4, 3))
    low, high = field.copy(), field.copy()
    # Each pair of opposite faces has the same area. Divide all weights
    # by the local volume. The independent variable is in units of h_j.
    for j, axis in enumerate(AXES):
        h = widths[..., j]
        for step in (-1, 1):
            neighbor = np.roll(field, -step, axis=axis)
            low = np.minimum(low, neighbor)
            high = np.maximum(high, neighbor)
            delta = step*.5*(1+np.roll(h, -step, axis=axis)/h)
            normal[..., 0, 0] += 1/h
            normal[..., j+1, 0] += delta/h
            normal[..., 0, j+1] += delta/h
            normal[..., j+1, j+1] += delta**2/h
            difference = (neighbor-field)/h[..., None]
            rhs[..., 0, :] += difference
            rhs[..., j+1, :] += delta[..., None]*difference

    slopes = np.linalg.solve(normal, rhs)[..., 1:, :]
    # The largest extrapolation over the six face centers occurs in a
    # pair +a,-a. The same per-component limiter applies to both signs.
    radius = .5*np.max(np.abs(slopes), axis=-2)
    room = np.minimum(high-field, field-low)
    alpha = np.divide(room, radius, out=np.ones_like(room), where=radius > 0)
    linear = np.diagonal(slopes, axis1=-2, axis2=-1)
    limited = linear*np.minimum(1., alpha)
    result = [np.sum(linear/widths, axis=-1), np.zeros(shape), np.zeros(shape)]
    for j, axis in enumerate(AXES):
        central = field[..., j]
        face = .5*(central+np.roll(central, -1, axis=axis))
        slope = limited[..., j]
        reconstructed = face+.25*(slope-np.roll(slope, -1, axis=axis))
        for dest, flux in zip(result[1:], (face, reconstructed), strict=True):
            dest += (flux-np.roll(flux, 1, axis=axis))/widths[..., j]
    return np.stack(result, axis=-1)
