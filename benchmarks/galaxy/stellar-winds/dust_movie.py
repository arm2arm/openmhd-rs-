#!/usr/bin/env python3
"""Render BC03 populations in the disc pair between measured 5 Myr samples."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

import light
from dust import extinction, transmission, SURFACE_CGS
from starlight import display

RUNS = ("kinetic", "thermal")
VIEWS = ("face", "edge")
WIDTHS = (1350, 1920)
WIDTH_GRID = np.array([.032, .065, .125, .200])  # kpc


def setup(filters, curve):
    global luminosity, attenuate, depth_per_column
    luminosity = light.model(filters)
    opacity = extinction(curve)
    attenuate, _ = transmission(filters, opacity, extended=True)
    depth_per_column = SURFACE_CGS * opacity(.55)


@lru_cache(maxsize=4)
def read(directory, case, i):
    with np.load(directory/case/f"{i:04d}.npz") as f:
        item = SimpleNamespace(**dict(f))
    item.t = float(item.t)
    if abs(item.t - i*.005) > 1e-12:
        raise ValueError(f"{case} sample {i} is out of order")
    return item


def interval(first, last):
    """The simulation only appends young stars. Match by checked identifiers."""
    n = len(first.ids)
    for field in ("ids", "tag", "mass", "z", "born"):
        np.testing.assert_array_equal(getattr(first, field), getattr(last, field)[:n])
    birth = last.born[n:]
    if (np.any(last.tag[n:] != 3) or np.any(birth <= first.t) or
            np.any(birth > last.t+1e-12) or np.any(np.diff(birth) < 0)):
        raise ValueError("unexpected birth history")


def interpolate(a, b, t):
    """Interpolate particle states in 3D for display. Never warp a sky map."""
    if abs(t-a.t) < 1e-12:
        return a
    if not a.t < t < b.t:
        raise ValueError("intermediate time outside snapshot interval")
    dt = b.t-a.t
    u = (t-a.t)/dt
    n = len(a.ids)
    end = n + np.searchsorted(b.born[n:], t+1e-12, side="right")
    # Cubic Hermite curve in the bulge frame with measured endpoint velocities.
    x = np.empty((end, 3))
    x[:n] = (1-u)**2*((1+2*u)*a.x + u*dt*a.v) + u*u*((3-2*u)*b.x[:n] - (1-u)*dt*b.v[:n])
    sigma = b.sigma[:, :end].copy()
    sigma[:, :n] = (1-u)*a.sigma + u*b.sigma[:, :n]
    # New stars have one measured endpoint. Trace back at the first saved
    # velocity only as far as the recorded birth. Hold the first column.
    x[n:] = b.x[n:end] + (t-b.t)*b.v[n:end]
    return SimpleNamespace(t=t, tag=b.tag[:end], mass=b.mass[:end], born=b.born[:end],
                           z=b.z[:end], x=x, sigma=sigma)


def deposit(x, y, light_4, width, height, sigma):
    """Bilinear subpixel deposition, then a flux-normalised Gaussian in kpc."""
    scale = width/30.
    p, q = width/2+x*scale-.5, height/2-y*scale-.5
    i, j = np.floor(p).astype(int), np.floor(q).astype(int)
    f, g = p-i, q-j
    cells, weights, sources = [], [], []
    for dx, wx in ((0, 1-f), (1, f)):
        for dy, wy in ((0, 1-g), (1, g)):
            ok = (i+dx >= 0) & (i+dx < width) & (j+dy >= 0) & (j+dy < height)
            cells.append((j[ok]+dy)*width+i[ok]+dx)
            weights.append(wx[ok]*wy[ok])
            sources.append(np.flatnonzero(ok))
    indices, w, source = map(np.concatenate, (cells, weights, sources))
    planes = np.empty((4, height, width), dtype=np.float32)
    for c, plane in enumerate(planes):
        flat = np.bincount(indices, w*light_4[source, c], minlength=width*height)
        gaussian_filter(flat.reshape(height, width).astype(np.float32), sigma*scale,
                        output=plane, mode="constant")
    return planes*scale**2


def project(s, intrinsic, axis, width):
    tau = s.sigma[axis-1]*depth_per_column
    factor = attenuate(s, s.t, tau)
    if not (np.all(factor > 0) and np.all(factor <= 1)):
        raise ValueError("invalid extinction")
    np.testing.assert_array_equal(factor[tau == 0], 1.)
    # Keep an intrinsic V channel through exactly the same projection.
    light_4 = np.column_stack((intrinsic*factor, intrinsic[:, 0]))
    height = width if axis == 1 else width//3
    # Blend adjacent kernel widths in log space so changing neighbours cannot
    # produce a jump at an arbitrary bin boundary.
    xy = s.x[:, [0, axis]]
    distance = cKDTree(xy).query(xy, k=[9])[0][:, 0]
    level = np.interp(np.log(np.maximum(1.e-12, .52*distance)),
                      np.log(WIDTH_GRID), np.arange(len(WIDTH_GRID)))
    planes = np.zeros((4, height, width), dtype=np.float32)
    for i, sigma in enumerate(WIDTH_GRID):
        blend = 1.-abs(level-i)
        use = blend > 0
        if use.any():
            planes += deposit(xy[use, 0], xy[use, 1], light_4[use]*blend[use, None], width, height, sigma)
    if (not np.isfinite(planes).all() or np.any(planes < 0) or
            np.any(planes[0] > planes[3]) or not np.any(planes[3] > 0)):
        raise ValueError("invalid light in projection")
    totals = planes.sum((1, 2), dtype=np.float64)
    stats = dict(v_lost=float(1-totals[0]/totals[3]), tau_max=float(tau.max()),
                 aperture_lnu=(totals*(30./width)**2).tolist())
    return display(planes[:3].transpose(1, 2, 0)), stats


def render(directory, dest, case, number):
    """Five 1 Myr images per 5 Myr interval, plus the 500 Myr endpoint."""
    a = read(directory, case, number)
    b = read(directory, case, number+1) if number < 100 else None
    if b is not None:
        interval(a, b)
    folder = dest/case
    folder.mkdir(exist_ok=True, parents=True)
    for tick in range(5*number, 5*number+(5 if b else 1)):
        s = interpolate(a, b, .001*tick)
        age = np.where(s.tag == 3, s.t-s.born, s.t+np.where(s.tag == 2, 10., 5.))
        intrinsic = luminosity(age, s.z, s.mass)
        info = dict(case=case, myr=tick, measured=tick % 5 == 0, stars=len(s.x))
        for axis, (view, width) in enumerate(zip(VIEWS, WIDTHS), 1):
            image, info[view] = project(s, intrinsic, axis, width)
            image.save(folder/f"{view}-{tick:04d}.png", compress_level=1)
        tmp = folder/f"{tick:04d}.tmp"
        tmp.write_text(json.dumps(info, allow_nan=False)+"\n")
        tmp.replace(folder/f"{tick:04d}.json")
    return case, number


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for key in ("cache", "filters", "curve", "output"):
        p.add_argument(key, type=Path)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--last", type=int, default=100)
    args = p.parse_args()
    with ProcessPoolExecutor(args.workers, initializer=setup, initargs=(args.filters, args.curve)) as pool:
        tasks = [pool.submit(render, args.cache, args.output, case, number)
                 for number in range(args.first, args.last+1) for case in RUNS]
        for task in tasks:
            print(*task.result(), flush=True)
