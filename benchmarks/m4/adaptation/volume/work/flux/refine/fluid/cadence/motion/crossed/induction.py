"""Independently recover the three magnetic divergences on product cells."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from product import Product
from moving import coordinate, plane, require

N = 8
DT = 1/512
MEAN = np.array([.25, 0., 0.])
GRID = (N,)*3
SITES = coordinate(N)+.5/N
CASES = [(path, clocks, force)
         for path in ("fixed", "advect", "fluid")
         for clocks in ("mixed", "fast")
         for force in ("off", "live")]


def maximum(x):
    result = float(np.abs(x).max())
    require(np.isfinite(result), "nonfinite error")
    return result


def near(x, y, tag, tol=1e-12):
    delta = maximum(np.subtract(x, y))
    require(delta <= tol, f"{tag} error {delta}")
    return delta


def geometry(site):
    xyz = np.indices(GRID)[::-1].reshape(3, -1).T
    lines = site[np.arange(N)*(N*N+N+1)]
    for k in range(3):
        near(site[:, k], lines[xyz[:, k], k], "common plane")
    product = Product(lines, 16)
    width = product.width[xyz, np.arange(3)].reshape(GRID+(3,))
    mid = product.front-.5*product.width
    centroid = mid[xyz, np.arange(3)].reshape(GRID+(3,))
    return width, centroid


def derivative(field, width, k):
    return (plane(field, k, 1)-plane(field, k, -1))/(2*width[..., k])


def compatible(a, width):
    """Separate arithmetic-face curl control, never used to update the gas."""
    return np.stack([derivative(a[..., j], width, i)-derivative(a[..., i], width, j)
                     for i, j in ((1, 2), (2, 0), (0, 1))], axis=-1)


def divergences(b, width, center):
    """Refit the six adjacent cell values with one intercept and three slopes."""
    design = np.zeros(GRID+(6, 4))
    target = np.empty(GRID+(6, 3))
    volume = width.prod(axis=-1)
    for k in range(3):
        weight = np.sqrt(volume/width[..., k])
        for sign in (-1, 1):
            j = 2*k+int(sign > 0)
            dx = plane(center, k, sign)[..., k]-center[..., k]
            dx -= np.round(dx)
            require((sign*dx > 0).all(), "periodic displacement")
            design[..., j, 0] = weight
            design[..., j, 1+k] = weight*dx
            target[..., j, :] = plane(b, k, sign)-b
    rhs = target*design[..., :1]
    trans = design.swapaxes(-1, -2)
    slopes = np.linalg.solve(trans@design, trans@rhs)[..., 1:, :]
    bound = np.minimum(target.max(axis=-2), -target.min(axis=-2)).clip(0.)
    largest = (.5*width[..., :, None]*np.abs(slopes)).max(axis=-2)
    alpha = np.divide(bound, largest, out=np.ones_like(bound), where=largest > 0).clip(0., 1.)
    diagonal = np.diagonal(slopes, axis1=-2, axis2=-1)
    means = np.zeros_like(volume)
    limited = np.zeros_like(volume)
    for k in range(3):
        normal = b[..., k]
        means += derivative(normal, width, k)
        step = .5*width[..., k]*diagonal[..., k]*alpha[..., k]
        face = .5*(normal+step+plane(normal-step, k, 1))
        limited += (face-plane(face, k, -1))/width[..., k]
    return np.stack([diagonal.sum(axis=-1), means, limited], axis=-1)


def exact():
    x, y, _ = (2*np.pi*SITES).T
    sx, sy = np.sinc(1/N), np.sinc(2/N)
    amp = 1e-3*sx*sy
    mode = amp*np.cos(x+2*y)
    b = MEAN+np.column_stack([2*mode, -mode, np.zeros_like(mode)])
    shape = GRID+(3,)
    width, center = geometry(SITES)
    div = divergences(b.reshape(shape), width, center)
    # Exact area averages on positive x and y faces retain the transverse sinc.
    fx = .25+.002*sy*np.cos(x+2*y+np.pi/N)
    fy = -.001*sx*np.cos(x+2*y+2*np.pi/N)
    net = N*sum(f-plane(f, k, -1) for k, f in enumerate(
        [fx.reshape(GRID), fy.reshape(GRID)]))
    near(net, 0., "exact normal flux", 1e-14)
    symbol = N*amp*np.sin(x+2*y)*(np.sin(4*np.pi/N)-2*np.sin(2*np.pi/N))
    for k in (0, 1):
        near(div[..., k].ravel(), symbol, "centered divergence symbol")
    return div.reshape(-1, 3), maximum(net)


def compare_baseline(path, fields, maxima):
    lines = path.read_text().splitlines()
    live = lines[:lines.index("RESUME")]
    rows = np.array([[float(v) for v in x.split()[2:]] for x in live
                     if x.startswith("MAGNETIC ")]).reshape(4, N**3, 6)
    near(rows[..., :3], fields[:-1], "baseline opening B")
    near(rows[..., 3:], fields[1:], "baseline closing B")
    endpoints = [[float(v) for v in x.split()[-3:]] for x in live if x.startswith("ENDPOINT ")]
    near(endpoints, maxima[::2], "baseline diagnostics")


def measure(case, raw, original=None):
    motion, clock, force = case
    require(case in CASES, "registered control")
    rows = iter(raw.decode("ascii").splitlines())
    header = next(rows).split()
    require(header[:4] == ["INDUCTION", *case] and len(header) == 5
            and float(header[-1]) == DT, "wrong case")

    def block(tag, prefix, count):
        q = []
        for i in range(N**3):
            values = next(rows).split()
            lead = [tag, *prefix, str(i)]
            require(values[:len(lead)] == lead and len(values) == len(lead)+count, "row order")
            q.append([float(v) for v in values[len(lead):]])
        require(np.isfinite(q).all(), "nonfinite row")
        return np.array(q)

    analytic, exact_flux = exact()
    exact_error = near(block("EXACT", [], 3), analytic, "manufactured field")
    counters, frames, fields = [], [], []
    for step in range(5):
        if step:
            close = next(rows).split()
            require(close[:2] == ["CLOSE", str(step)] and len(close) == 7, "closing order")
            ticks, mixed, cells, opened = map(int, close[2:6])
            work = float(close[6])
            require((mixed, cells, opened) == (0 if clock == "fast" else 1024,
                    1024 if clock == "fast" else 768, int(motion != "fixed")), "clock coverage")
            require(ticks > 0 and np.isfinite(work) and (work == 0) == (force == "off"),
                    "body force work")
            counters.append([ticks, mixed, cells, opened, work])
        q = block("CELL", [str(step)], 22)
        site, center, vol = q[:, :3], q[:, 3:6], q[:, 6]
        width, expected = geometry(site)
        near(center, expected.reshape(-1, 3), "cell centroids")
        near(vol, width.prod(axis=-1).ravel(), "cell volumes")
        if step == 0 or motion == "fixed":
            near(site, SITES, "stationary lattice")
        else:
            require(np.ptp(width.reshape(-1, 3), axis=0).min() > 1e-8, "missing deformation")
        a, b, reported, gas, pressure = q[:, 7:10], q[:, 10:13], q[:, 13:16], q[:, 16:21], q[:, 21]
        if step == 0:
            near(a, 0., "opening potential")
            near(b, MEAN, "opening field")
        require(gas[:, 0].min() > 0 and pressure.min() > 0, "positive pressure and mass")
        near(gas[:, 0].sum(), 1., "gas mass")
        internal = gas[:, 4]-.5*(gas[:, 1:4]**2).sum(axis=1)/gas[:, 0]
        near(pressure, (2/3)*(internal/vol-.5*(b*b).sum(axis=1)), "pressure")
        shape = GRID+(3,)
        recovered = divergences(b.reshape(shape), width, expected).reshape(-1, 3)
        worst = near(recovered, reported, "independent operators")
        near(vol@reported[:, 1:], 0., "face cancellation")
        mean_error = near(vol@b, MEAN, "harmonic mean")
        test_b = compatible(a.reshape(shape), width)
        centered = sum(derivative(test_b[..., k], width, k) for k in range(3))
        near(centered, 0., "commuting product control")
        maxima = np.max(np.abs(reported), axis=0)
        frames.append(dict(step=step, div=maxima.tolist(), signed=(vol@reported).tolist(),
                           replay_error=worst, mean_error=mean_error, field_change=maximum(b-MEAN),
                           compatible_div=maximum(centered),
                           compatible_difference=maximum(b-MEAN-test_b.reshape(-1, 3)),
                           passes=bool(maxima.max() <= 1e-10)))
        fields.append(b)
    require(next(rows, None) is None, "trailing rows")
    if original is not None and clock == "mixed" and motion != "fixed" and force == "live":
        compare_baseline(original / f"crossb-{motion}-spectral-g8p16-B-1/trace",
                         fields, [f["div"] for f in frames])
    return dict(case=case, trace=hashlib.sha256(raw).hexdigest(),
                manufactured=np.abs(analytic).max(axis=0).tolist(), exact_flux=exact_flux,
                manufactured_replay_error=exact_error, windows=counters, frames=frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs=3)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--original", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(tuple(args.case), args.trace.read_bytes(), args.original),
                     indent=2, allow_nan=False, sort_keys=True))
