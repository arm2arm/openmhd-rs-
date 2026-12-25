#!/usr/bin/env python3
"""Bars and the orbits of their stars, as registered in PROTOCOL.md.

    orbits.py test                        checks of the program against known answers
    orbits.py round RUN SPEED [SOFTENING [STARS [GYR]]]
                                          the disk before it has a bar, at an assumed pattern speed
    orbits.py bar RUN OUT.tsv             strength, angle and pattern speed of the bar at every picture
    orbits.py orbits RUN BAR.tsv NNNN OUT.npz [SOFTENING [STARS [GYR]]]
                                          orbit classes at the picture NNNN

Lengths in kpc, speeds in km/s, masses in 10^10 suns, time in kpc/(km/s) = 0.978 Gyr.
"""
import multiprocessing as mp
import os
import sys

import numpy as np
from scipy import fft, interpolate, optimize

G = 43007.1
GYR = 1 / 0.977792  # one Gyr in units of kpc/(km/s)
DARK, DISK, BULGE, YOUNG, HOLE = range(5)
CLASSES = ["irregular", "x1", "x2", "x4", "box", "4:1", "corotation", "outer Lindblad", "disk inside", "disk outside", "left the grid"]
CORES = int(os.environ.get("SLURM_CPUS_PER_TASK", os.cpu_count()))


# ---------------------------------------------------------------- pictures

def picture(run, number):
    """Time in Gyr, position and mass of all matter, and position, velocity and kind of the bodies, about the bulge."""
    raw = open(f"{run}/snap-{number:04d}.bin", "rb").read()
    cells, count = map(int, np.frombuffer(raw, "<u8", 2))
    time = np.frombuffer(raw, "<f8", 1, 16)[0]
    gas = np.frombuffer(raw, "<f4", cells * 7, 24).reshape(-1, 7).astype(float)
    body = np.frombuffer(raw, "<f4", count * 6, 24 + 28 * cells).reshape(-1, 6).astype(float)
    raw = open(f"{run}/speed-{number:04d}.bin", "rb").read()
    assert np.frombuffer(raw, "<u8", 1)[0] == count, "speeds and picture differ"
    v = np.frombuffer(raw, "<f4", count * 3, 8).reshape(-1, 3).astype(float)
    x, kind = body[:, :3], body[:, 4].astype(int)
    bulge = kind == BULGE
    c = np.median(x[bulge], 0)
    for r in (3, 1.5, 0.7, 0.7):
        near = bulge & (((x - c) ** 2).sum(1) < r * r)
        c = x[near].mean(0)
    near = np.isin(kind, (DISK, BULGE, YOUNG)) & (((x - c) ** 2).sum(1) < 1)
    x, v = x - c, v - np.average(v[near], axis=0, weights=body[near, 3])
    return time, np.vstack([gas[:, :3] - c, x]), np.r_[gas[:, 3], body[:, 3]], x, v, kind, body[:, 3]


def wave(x, m):
    """Relative m = 2 amplitude and phase in rings of 0.5 kpc out to 8 kpc, and the strength, radius and phase of the bar."""
    r, phi = np.hypot(x[:, 0], x[:, 1]), np.arctan2(x[:, 1], x[:, 0])
    ring = (r / 0.5).astype(int)
    keep = ring < 16
    total = np.bincount(ring[keep], m[keep], 16)
    two = np.bincount(ring[keep], (m * np.cos(2 * phi))[keep], 16) + 1j * np.bincount(ring[keep], (m * np.sin(2 * phi))[keep], 16)
    a = np.abs(two) / total
    # The bar reaches as far as the direction stays the same within 20 degrees. Farther out are spiral arms.
    end = 2
    while end < 16 and abs(np.angle(two[end] / two[:end].sum())) < np.radians(40):
        end += 1
    k = int(np.argmax(a[:end]))
    return a, a[k], 0.5 * (k + 0.5), 0.5 * np.angle(two[: k + 1].sum())


def bar(run, out):
    rows = []
    number = 0
    while os.path.exists(f"{run}/speed-{number:04d}.bin"):
        time, _, _, x, v, kind, m = picture(run, number)
        s = np.isin(kind, (DISK, YOUNG))
        a, strength, radius, angle = wave(x[s], m[s])
        sense = np.sign((m[s] * (x[s, 0] * v[s, 1] - x[s, 1] * v[s, 0])).sum())
        rows.append((number, time, strength, radius, angle, sense, *a))
        number += 1
    rows = np.array(rows)
    t, angle = rows[:, 1], np.unwrap(rows[:, 4], period=np.pi)
    speed = np.full(len(t), np.nan)
    for i in range(len(t)):  # slope of the angle over 0.1 Gyr around the picture
        near = np.abs(t - t[i]) <= 0.05 + 1e-6
        if near.sum() >= 5:
            speed[i] = np.polyfit(t[near] * GYR, angle[near], 1)[0]
    # The bar exists from the first time after which the strength stays above 0.2 for 0.2 Gyr.
    born = np.nan
    for i in range(len(t)):
        span = (t >= t[i]) & (t <= t[i] + 0.2 + 1e-6)
        if t[-1] >= t[i] + 0.2 - 1e-6 and (rows[span, 2] > 0.2).all():
            born = t[i]
            break
    with open(out, "w") as f:
        f.write(f"# bar from {born:.3f} Gyr\npicture\tgyr\tstrength\tradius\tangle\tspeed\tsense\t" + "\t".join(f"a{0.25 + 0.5 * k:.2f}" for k in range(16)) + "\n")
        for row, an, sp in zip(rows, angle, speed):
            f.write(f"{int(row[0])}\t{row[1]:.4f}\t{row[2]:.4f}\t{row[3]:.2f}\t{an:.4f}\t{sp:.3f}\t{int(row[5])}\t" + "\t".join(f"{q:.4f}" for q in row[6:]) + "\n")
    print(run, f"{len(rows)} pictures, last at {t[-1]:.2f} Gyr with strength {rows[-1, 2]:.3f}, bar from {born:.3f} Gyr")


# --------------------------------------------------------------- potential

def spline(u):
    """Weights of the three nearest points of the quadratic spline, their slopes, and the first point."""
    i = np.floor(u + 0.5).astype(np.int64)
    d = u - i
    return i - 1, np.stack([0.5 * (0.5 - d) ** 2, 0.75 - d * d, 0.5 * (0.5 + d) ** 2]), np.stack([d - 0.5, -2 * d, d + 0.5])


class Mesh:
    """Potential of point masses on n points a side of spacing h around the centre, for free space."""

    def __init__(self, x, m, half, h, softening):
        self.h, self.n = h, np.round(2 * np.array(half) / h).astype(int)
        self.low = -h * (self.n - 1) / 2
        rho = np.zeros(self.n, "f4").ravel()
        for part in np.array_split(np.arange(len(m)), max(1, len(m) // 500000)):
            i, w, _ = spline((x[part] - self.low) / h)
            for a in range(3):
                for b in range(3):
                    for c in range(3):
                        cell = ((i[:, 0] + a) * self.n[1] + i[:, 1] + b) * self.n[2] + i[:, 2] + c
                        rho += np.bincount(cell, m[part] * w[a, :, 0] * w[b, :, 1] * w[c, :, 2], rho.size).astype("f4")
        size = 2 * self.n
        d = [h * np.minimum(np.arange(s), s - np.arange(s)) for s in size]
        kernel = -G / np.sqrt(d[0][:, None, None] ** 2 + d[1][:, None] ** 2 + d[2] ** 2 + softening**2).astype("f4")
        wave = fft.rfftn(rho.reshape(self.n), size, workers=CORES) * fft.rfftn(kernel, workers=CORES)
        self.phi = fft.irfftn(wave, size, workers=CORES)[: self.n[0], : self.n[1], : self.n[2]].astype(float).ravel()

    def inside(self, x):
        return (np.abs(x) < -self.low - 5 * self.h).all(1)

    def __call__(self, x):
        """Potential and acceleration, both from the same spline, so that they agree exactly."""
        i, w, s = spline((x - self.low) / self.h)
        base = (i[:, 0] * self.n[1] + i[:, 1]) * self.n[2] + i[:, 2]
        step = ((np.arange(3)[:, None, None] * self.n[1] + np.arange(3)[:, None]) * self.n[2] + np.arange(3)).ravel()
        p = self.phi[base[:, None] + step].reshape(-1, 3, 3, 3)
        z0, z1 = np.einsum("pabc,cp->pab", p, w[:, :, 2]), np.einsum("pabc,cp->pab", p, s[:, :, 2])
        y0, y1, y2 = np.einsum("pab,bp->pa", z0, w[:, :, 1]), np.einsum("pab,bp->pa", z0, s[:, :, 1]), np.einsum("pab,bp->pa", z1, w[:, :, 1])
        f = lambda q, k: np.einsum("pa,ap->p", q, k[:, :, 0])
        return f(y0, w), -np.stack([f(y0, s), f(y1, w), f(y2, w)], 1) / self.h


def _phi(x):
    return SHARED(x)[0]


class Matter:
    """All matter on two nested meshes, made symmetric about the centre, the plane and the long axis of the bar."""

    def __init__(self, x, m, softening, wide=(48, 48, 48), fine=(20, 20, 5), n=(384, 512), waves=8):
        x = np.vstack([x * s for s in ((1, 1, 1), (-1, -1, 1), (1, 1, -1), (-1, -1, -1))])
        m = np.tile(m / 4, 4)
        h = 2 * wide[0] / n[0]
        keep = (np.abs(x) < np.array(wide) - 2 * h).all(1)  # what lies outside is close to round and pulls little
        x, m = x[keep], m[keep]
        g = 2 * fine[0] / n[1]
        near = (np.abs(x) < np.array(fine) - 2 * g).all(1)
        self.wide = Mesh(x, m, wide, h, softening)
        self.fine = Mesh(x[near], m[near], fine, g, softening)
        rest = Mesh(x[~near], m[~near], wide, h, softening)
        axes = [low + g * np.arange(k) for low, k in zip(self.fine.low, self.fine.n)]
        points = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        global SHARED
        SHARED = rest
        with mp.get_context("fork").Pool(CORES) as pool:
            self.fine.phi += np.concatenate(pool.map(_phi, np.array_split(points, 256)))
        if waves is not None:
            self.smooth(waves)

    def smooth(self, waves):
        """Keep only the even waves around the centre up to `waves`, with the long axis of the bar as mirror."""
        global SHARED
        r = np.r_[np.arange(0, 10, 0.05), np.arange(10, 48, 0.2)]
        turns = 64
        phi = 2 * np.pi * (np.arange(turns) + 0.5) / turns
        for mesh in (self.wide, self.fine):
            z = mesh.low[2] + mesh.h * np.arange(mesh.n[2])
            half = z[: mesh.n[2] // 2]
            reach = min(-mesh.low[0], -mesh.low[1]) - 2.5 * mesh.h
            ring = r[r < reach]
            low = np.maximum(half, mesh.low[2] + 2.5 * mesh.h)
            points = np.stack(np.broadcast_arrays((ring[:, None, None] * np.cos(phi)), (ring[:, None, None] * np.sin(phi)), low[None, :, None]), -1)
            SHARED = mesh
            with mp.get_context("fork").Pool(CORES) as pool:
                values = np.concatenate(pool.map(_phi, np.array_split(points.reshape(-1, 3), 256))).reshape(points.shape[:3])
            x, y = (mesh.low[k] + mesh.h * np.arange(mesh.n[k]) for k in (0, 1))
            big, angle = np.hypot(x[:, None], y), np.arctan2(y, x[:, None])
            inside = big < ring[-1]
            new = np.zeros((inside.sum(), len(half)))
            for m in range(0, waves + 1, 2):  # an even wave cos(m phi) has no part along the sine, by the mirror
                part = (values * np.cos(m * phi)).mean(2) * (1 if m == 0 else 2)
                new += interpolate.CubicSpline(ring, part, axis=0)(big[inside]) * np.cos(m * angle[inside])[:, None]
            grid = mesh.phi.reshape(mesh.n)
            grid[inside] = np.concatenate([new, new[:, ::-1]], 1)
            mesh.phi = grid.ravel()

    def __call__(self, x):
        """Potential and acceleration. The fine mesh fades out over its last 1 kpc, so that no star meets a step."""
        edge = -self.fine.low - 5 * self.fine.h
        d = np.clip(edge - np.abs(x), 0, 1)
        part = d * d * (3 - 2 * d)
        share = part.prod(1)
        there, near = self.wide.inside(x) & (share < 1), share > 0
        phi, a = np.full(len(x), np.nan), np.zeros_like(x)
        phi[near] = 0
        if near.any():
            p, q = self.fine(x[near])
            phi[near], a[near] = share[near] * p, share[near, None] * q
        phi[there & ~near] = 0
        if there.any():
            p, q = self.wide(x[there])
            w = 1 - share[there]
            phi[there] += w * p
            a[there] += w[:, None] * q
        both = np.nonzero(there & near)[0]
        if len(both):
            gap = self.fine(x[both])[0] - self.wide(x[both])[0]
            slope = np.where((d > 0) & (d < 1), -6 * d * (1 - d) * np.sign(x), 0)[both]
            others = np.stack([part[both][:, [1, 2]].prod(1), part[both][:, [0, 2]].prod(1), part[both][:, [0, 1]].prod(1)], 1)
            a[both] -= gap[:, None] * slope * others
        return phi, a


# ------------------------------------------------------------------ orbits

def turn(x, angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.stack([c * x[:, 0] - s * x[:, 1], s * x[:, 0] + c * x[:, 1], x[:, 2]], 1)


def follow(field, x, v, speed, time, step, every):
    """Paths in the frame of the bar, which lies along x and turns with `speed`, and the change of the Jacobi energy."""
    steps = int(round(time / step / every)) * every
    path = np.empty((steps // every, len(x), 3))
    phi, a = field(x)
    energy = lambda phi, x, v: phi + 0.5 * (v**2).sum(1) - speed * (x[:, 0] * v[:, 1] - x[:, 1] * v[:, 0])
    first, lost = energy(phi, x, v), np.zeros(len(x), bool)
    scale = np.abs(0.5 * (v**2).sum(1)) + np.abs(speed * (x[:, 0] * v[:, 1] - x[:, 1] * v[:, 0])) + 1e-300
    for n in range(1, steps + 1):
        v = v + 0.5 * step * a
        x = x + step * v
        angle = speed * step * n
        phi, a = field(turn(x, -angle))
        gone = np.isnan(phi)
        if gone.any():
            lost |= gone
        a = turn(a, angle)
        v = v + 0.5 * step * a
        if n % every == 0:
            path[n // every - 1] = turn(x, -angle)
    return path, np.abs(energy(phi, x, v) - first) / np.maximum(np.abs(first), scale), lost


def spectrum(y):
    y = y - y.mean(0)
    size = 8 * fft.next_fast_len(len(y))
    return np.abs(fft.rfft(y * np.hanning(len(y))[:, None], size, axis=0)), size


def peak(p, size, dt):
    """The highest peak of each column, refined between the bins."""
    k = np.clip(np.argmax(p, 0), 1, len(p) - 2)
    a, b, d = (np.log(p[k + q, np.arange(p.shape[1])] + 1e-300) for q in (-1, 0, 1))
    shift = np.where(a - 2 * b + d < 0, 0.5 * (a - d) / np.minimum(a - 2 * b + d, -1e-300), 0)
    return (k + shift) / (size * dt)


def frequency(y, dt):
    """Main frequency of each column: the peak of its Fourier transform with a Hann window."""
    return peak(*spectrum(y), dt)


def lasting(y, dt):
    """Whether the main line of each half is also in the other half: a local peak at least half as high as the highest one,
    with a frequency within 5%, or within a quarter of one turn per half for slow motions."""
    half = len(y) // 2
    parts = [spectrum(q) for q in (y[:half], y[half : 2 * half])]
    f = [peak(p, size, dt) for p, size in parts]
    good = np.ones(y.shape[1], bool)
    for one, (p, size) in ((f[0], parts[1]), (f[1], parts[0])):
        bins = np.arange(len(p))[:, None] / (size * dt)
        near = np.abs(bins - one) <= np.maximum(0.05 * one, 0.25 / (half * dt)) + 0.5 / (size * dt)
        top = np.zeros_like(near)
        top[1:-1] = (p[1:-1] >= p[:-2]) & (p[1:-1] >= p[2:])
        good &= (near & top & (p >= 0.5 * p.max(0))).any(0)
    return good


def measure(path, dt):
    """Frequencies f_x, f_z, f_R, the mean rate of rotation f_phi, the mean radius, and whether f_x and f_R last."""
    x, y, z = path[..., 0], path[..., 1], path[..., 2]
    r = np.hypot(x, y)
    phi = np.unwrap(np.arctan2(y, x), axis=0)
    fx, fz, fr = (frequency(q, dt) for q in (x, z, r))
    fphi = (phi[-1] - phi[0]) / (2 * np.pi * dt * (len(x) - 1))
    return dict(fx=fx, fz=fz, fr=fr, fphi=fphi, radius=r.mean(0), regular=lasting(x, dt) & lasting(r, dt), wide=np.sqrt((x**2).mean(0)), tall=np.sqrt((y**2).mean(0)), high=np.sqrt((z**2).mean(0)))


def classify(q, corotation, lost):
    """Number of the class in CLASSES, and which bar orbits are bananas. The order is that of PROTOCOL.md."""
    ratio = q["fphi"] / q["fr"]
    inbar = (np.abs(q["fr"] / q["fx"] - 2) <= 0.1) & (q["radius"] < corotation)
    box = np.abs(q["fphi"]) < 0.9 * q["fx"]  # passes the centre on both sides
    kind = np.select(
        [lost, ~q["regular"], inbar & box, inbar & (q["fphi"] < 0), inbar & (q["tall"] > q["wide"]), inbar,
         np.abs(ratio - 0.25) <= 0.025, np.abs(ratio) <= 0.025, np.abs(ratio + 0.5) <= 0.05, q["radius"] < corotation],
        [10, 0, 4, 3, 2, 1, 5, 6, 7, 8], 9)
    return kind, (kind >= 1) & (kind <= 4) & (np.abs(q["fz"] / q["fx"] - 2) <= 0.1)


def _work(part):
    field, x, v, speed, time, step, every = SHARED
    path, error, lost = follow(field, x[part], v[part], speed, time, step, every)
    return measure(path, step * every), error, lost


def survey(field, x, v, speed, time, step=0.00025 * GYR, every=4, chunk=250):
    global SHARED
    SHARED = field, x, v, speed, time, step, every
    with mp.get_context("fork").Pool(CORES) as pool:
        done = pool.map(_work, np.array_split(np.arange(len(x)), max(1, len(x) // chunk)), chunksize=1)
    return {k: np.concatenate([d[0][k] for d in done]) for k in done[0][0]}, *(np.concatenate([d[i] for d in done]) for i in (1, 2))


def corotation(field, speed):
    """Radius at which the circular rate, from the pull averaged around the centre, equals the pattern speed."""
    r, phi = np.linspace(0.25, 28, 400), np.arange(32) * np.pi / 16
    x = np.stack([np.outer(r, np.cos(phi)), np.outer(r, np.sin(phi)), np.zeros((400, 32))], -1).reshape(-1, 3)
    pull = -(field(x)[1] * x).sum(1).reshape(400, 32).mean(1) / r
    rate = np.sqrt(np.maximum(pull / r, 0))
    below = np.nonzero(rate < speed)[0]
    return r[below[0]] if len(below) else r[-1]


def orbits(run, table, number, out, softening=0.15, stars=20000, gyr=3.0):
    rows = np.genfromtxt(table, names=True, skip_header=1, delimiter="\t")
    row = rows[rows["picture"] == number][0]
    time, xa, ma, x, v, kind, m = picture(run, number)
    sense = row["sense"]
    flip = np.array([1, sense, 1])  # the disk always turns counterclockwise
    xa, x, v = (turn(q * flip, -row["angle"] * sense) for q in (xa, x, v))
    speed = row["speed"] * sense
    field = Matter(xa, ma, softening)
    disk = np.nonzero(np.isin(kind, (DISK, YOUNG)) & (np.hypot(x[:, 0], x[:, 1]) < 15) & (np.abs(x[:, 2]) < 15))[0]
    pick = np.random.default_rng(number).choice(disk, min(stars, len(disk)), replace=False, p=m[disk] / m[disk].sum())
    q, error, lost = survey(field, x[pick], v[pick], speed, gyr * GYR)
    rc = corotation(field, speed)
    group, banana = classify(q, rc, lost)
    np.savez_compressed(out, time=time, speed=speed, corotation=rc, strength=row["strength"], group=group, banana=banana, start=x[pick], error=error, young=kind[pick] == YOUNG, **q)
    share = np.bincount(group, minlength=len(CLASSES)) / len(group)
    print(f"{run} {time:.2f} Gyr, pattern speed {speed:.1f}, corotation {rc:.2f} kpc, Jacobi energy {np.nanmedian(error):.1e}, 99% below {np.nanpercentile(error, 99):.1e}:", ", ".join(f"{c} {100 * s:.1f}%" for c, s in zip(CLASSES, share)), f"bananas {100 * banana.mean():.1f}%")


# ------------------------------------------------------------------- tests

def logarithmic(x, core=0.03, q=0.8):
    s = core**2 + x[:, 0] ** 2 + x[:, 1] ** 2 / q**2 + x[:, 2] ** 2 / q**2
    return 0.5 * np.log(s), -np.stack([x[:, 0], x[:, 1] / q**2, x[:, 2] / q**2], 1) / s[:, None]


def closed(y0, vx, speed, energy):
    """Closed orbit that crosses the short axis at right angles, near y0, with the sense of vx. Returns y0 and vx in the turning frame."""
    def start(y):
        phi = logarithmic(np.array([[0, y, 0.0]]))[0][0] - 0.5 * (speed * y) ** 2
        return np.sign(vx) * np.sqrt(2 * (energy - phi))

    def miss(y):  # speed along y at the next crossing of the short axis
        s, step = np.array([0, y, start(y), 0.0]), 0.002
        def rate(s):
            a = logarithmic(np.array([[s[0], s[1], 0.0]]))[1][0]
            return np.array([s[2], s[3], a[0] + 2 * speed * s[3] + speed**2 * s[0], a[1] - 2 * speed * s[2] + speed**2 * s[1]])
        for n in range(20000):
            k1 = rate(s); k2 = rate(s + 0.5 * step * k1); k3 = rate(s + 0.5 * step * k2); k4 = rate(s + step * k3)
            new = s + step * (k1 + 2 * k2 + 2 * k3 + k4) / 6
            if n > 2 and new[0] * s[0] < 0:
                f = s[0] / (s[0] - new[0])
                return s[3] + f * (new[3] - s[3])
            s = new
        return np.nan

    y = optimize.brentq(miss, *y0, xtol=1e-6)
    return y, start(y)


def test():
    good = True

    def check(name, value, limit):
        nonlocal good
        good &= bool(value <= limit)
        print(f"{'pass' if value <= limit else 'FAIL'}  {name}: {value:.2e}, limit {limit:.0e}")

    rng = np.random.default_rng(1)
    # Force of a Plummer sphere of 5e10 suns with a core of 2 kpc.
    count, a = 4_000_000, 2.0
    r = a / np.sqrt(((np.arange(count) + 0.5) / count) ** (-2 / 3) - 1)
    d = rng.normal(size=(count, 3))
    d *= (r / np.sqrt((d**2).sum(1)))[:, None]
    field = Matter(d, np.full(count, 5.0 / count), 0.02)
    p = rng.normal(size=(4000, 3))
    p *= (rng.uniform(1, 10, 4000) / np.sqrt((p**2).sum(1)))[:, None]
    exact = -G * 5 * p / ((p**2).sum(1) + a * a)[:, None] ** 1.5
    check("force of a Plummer sphere, largest error", np.max(np.sqrt(((field(p)[1] - exact) ** 2).sum(1) / (exact**2).sum(1))), 0.02)
    # Frequencies of a harmonic oscillator.
    w = 2 * np.pi * np.array([5.0, 7.3, 11.7])
    x = rng.normal(size=(200, 3))
    path, _, _ = follow(lambda x: (0.5 * (w**2 * x * x).sum(1), -w * w * x), x, np.zeros_like(x), 0.0, 3.0, 0.00025, 4)
    check("frequencies of an oscillator, largest error", max(np.max(np.abs(frequency(path[..., i], 0.001) / f - 1)) for i, f in ((0, 5), (1, 7.3), (2, 11.7))), 1e-3)
    # Orbits in a turning logarithmic bar.
    good &= known()
    # Regular and chaotic orbits of the same bar, told apart by the growth of a tiny distance.
    x, v, chaotic = chaos(rng)
    q = measure(follow(logarithmic, x, v, 1.0, 60.0, 0.0005, 8)[0], 0.004)
    print(f"      {chaotic.sum()} chaotic and {(~chaotic).sum()} regular orbits")
    print(f"      chaotic orbits called irregular: {100 * (1 - q['regular'][chaotic].mean()):.0f}%, no limit")
    check("regular orbits called irregular", 1 - q["regular"][~chaotic].mean(), 0.1)
    print("ALL PASS" if good else "NOT ALL PASS")
    return good


def known():
    """Orbits of known kind in a turning logarithmic bar, each a little off its closed orbit."""
    energy = -1.5
    y1, v1 = closed((0.01, 0.025), -1, 1.0, energy)
    y2, v2 = closed((0.13, 0.17), -1, 1.0, energy)
    y4, v4 = closed((0.09, 0.14), 1, 1.0, energy)
    # A small push from the point between the ends of the bar where a star turns with it.
    y0 = optimize.brentq(lambda y: logarithmic(np.array([[0, y, 0.0]]))[1][0, 1] + y, 0.5, 1.5)
    cases = [("x1", (0, y1), (v1, 0)), ("x2", (0, y2), (v2, 0)), ("x4", (0, y4), (v4, 0)), ("box", (0.1, 0.05), (0, 0)), ("corotation", (0.02, y0), (0, 0.02))]
    x = np.array([[*c[1], 0.004] for c in cases])
    x[2, 2] = 0  # the x4 family tips out of the plane if it is pushed (Heisler, Merritt & Schwarzschild 1982)
    v = np.array([[*c[2], 0.0] for c in cases]) * 1.01
    v[:, 0] -= x[:, 1]  # to the frame at rest
    v[:, 1] += x[:, 0]
    path, error, lost = follow(logarithmic, x, v, 1.0, 60.0, 0.0005, 8)
    q = measure(path, 0.004)
    group, _ = classify(q, 1.0, lost)
    for k, (name, *_) in enumerate(cases):
        print(f"{'pass' if CLASSES[group[k]] == name else 'FAIL'}  {name} orbit called {CLASSES[group[k]]}: f_R/f_x {q['fr'][k] / q['fx'][k]:.3f}, f_phi/f_R {q['fphi'][k] / q['fr'][k]:.3f}, f_phi/f_x {q['fphi'][k] / q['fx'][k]:.3f}, Jacobi energy {error[k]:.1e}")
    return all(CLASSES[g] == c[0] for g, c in zip(group, cases))


def chaos(rng, count=400):
    """Orbits inside corotation of the logarithmic bar, and whether a distance of 1e-8 grows ten thousand times faster than in regular ones."""
    energy = rng.uniform(-1.5, -0.55, count)
    x = np.zeros((count, 3))
    x[:, 1] = rng.uniform(0.02, 0.6, count)
    for _ in range(50):  # stay where this energy is allowed
        room = 2 * (energy - logarithmic(x)[0] + 0.5 * x[:, 1] ** 2)
        x[room <= 0, 1] *= 0.9
    speed = np.sqrt(np.maximum(2 * (energy - logarithmic(x)[0] + 0.5 * x[:, 1] ** 2), 0))
    way = rng.uniform(0, 2 * np.pi, count)
    v = np.stack([speed * np.cos(way) - x[:, 1], speed * np.sin(way), np.zeros(count)], 1)
    a, _, _ = follow(logarithmic, x, v, 1.0, 60.0, 0.0005, 400)
    b, _, _ = follow(logarithmic, x + [1e-8, 0, 0], v, 1.0, 60.0, 0.0005, 400)
    apart = np.sqrt(((a - b) ** 2).sum(2))
    return x, v, apart[-30:].max(0) > 1e-2


def round_disk(run, speed, softening=0.15, stars=20000, gyr=3.0):
    """The first picture, before any bar: how many of its orbits are taken for bar orbits at this pattern speed."""
    time, xa, ma, x, v, kind, m = picture(run, 0)
    sense = np.sign((x[kind == DISK, 0] * v[kind == DISK, 1] - x[kind == DISK, 1] * v[kind == DISK, 0]).sum())
    xa, x, v = (q * np.array([1, sense, 1]) for q in (xa, x, v))
    field = Matter(xa, ma, softening)
    pick = np.random.default_rng(0).choice(np.nonzero((kind == DISK) & (np.hypot(x[:, 0], x[:, 1]) < 15))[0], stars, replace=False)
    q, error, lost = survey(field, x[pick], v[pick], speed, gyr * GYR)
    group, _ = classify(q, corotation(field, speed), lost)
    share = np.bincount(group, minlength=len(CLASSES)) / len(group)
    print(f"round disk, pattern speed {speed:.0f}, corotation {corotation(field, speed):.2f} kpc:", ", ".join(f"{c} {100 * s:.1f}%" for c, s in zip(CLASSES, share)))
    for name, value, limit in (("share of bar orbits", share[1:5].sum(), 0.05), ("share of irregular orbits", share[0], 0.1), ("Jacobi energy, median error", np.median(error), 1e-3)):
        print(f"{'pass' if value <= limit else 'FAIL'}  {name}: {value:.2e}, limit {limit:.0e}")
    return q, group


if __name__ == "__main__":
    np.seterr(all="ignore")
    what, rest = sys.argv[1], sys.argv[2:]
    if what == "test":
        sys.exit(0 if test() else 1)
    elif what == "round":
        round_disk(rest[0], *(f(q) for f, q in zip((float, float, int, float), rest[1:])))
    elif what == "bar":
        bar(*rest)
    elif what == "orbits":
        orbits(rest[0], rest[1], int(rest[2]), rest[3], *(f(q) for f, q in zip((float, int, float), rest[4:])))
