"""Recompute exact cell averages, motion and budget diagnostics from a case trace."""
import argparse
import gzip
import io
import json
from pathlib import Path

import numpy as np

GAMMA = 1.4
ORDER = 16
NODES, WEIGHTS = np.polynomial.legendre.leggauss(ORDER)
END = {"wave": 0.125, "sod": 0.0625}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def wave(x, time):
    """Invert the simple-wave characteristic map with a bracket covering all speeds."""
    require(0 <= time <= END["wave"], "wave outside reference time window")
    lo, hi = x - 1.13 * time, x - 0.87 * time
    for _ in range(55):
        foot = (lo + hi) / 2
        u = 0.1 * np.sin(2 * np.pi * foot)
        left = foot + (1 + (GAMMA + 1) * u / 2) * time < x
        lo, hi = np.where(left, foot, lo), np.where(left, hi, foot)
    sound = 1 + (GAMMA - 1) * 0.05 * np.sin(np.pi * (lo + hi))
    return sound ** (2 / (GAMMA - 1))


def star():
    """Match the left isentropic rarefaction and the right Rankine-Hugoniot jump."""
    g = GAMMA
    beta = (g - 1) / (g + 1)
    cl, cr = g**0.5, (g * 0.1 / 0.125)**0.5

    def fan_velocity(p):
        return 2 * cl * (1 - p**((g - 1) / (2 * g))) / (g - 1)

    lower, upper = 0.1, 1.
    for _ in range(64):
        p = (lower + upper) / 2
        jump = (p - 0.1) * (2 / ((g + 1) * 0.125 * (p + 0.1 * beta)))**0.5
        if jump > fan_velocity(p):
            upper = p
        else:
            lower = p
    speed = fan_velocity(p)
    shock = cr * (((g + 1) * p / 0.1 + (g - 1)) / (2 * g))**0.5
    require(abs(speed - jump) < 1e-14, "star matching")
    edges = np.array([-cl, speed - cl * p**((g - 1) / (2 * g)), speed, shock])
    return edges, p**(1 / g), 0.125 * (p / 0.1 + beta) / (beta * p / 0.1 + 1)


EDGES, RHO_L, RHO_R = star()


def sod(x, time):
    """Density of two noninteracting, reflected fans in a periodic unit box."""
    require(0 <= time <= END["sod"], "Sod outside reference time window")
    distance = np.abs(np.remainder(x, 1.) - 0.5) - 0.25
    if not time:
        return np.where(distance < 0, 1., 0.125)
    s = distance / time
    g = GAMMA
    fan = (2 - (g - 1) * s / g**0.5) / (g + 1)
    return np.select([s < edge for edge in EDGES],
                     [1., np.maximum(0., fan)**(2 / (g - 1)), RHO_L, RHO_R], 0.125)


def exact_average(case, time, center, width):
    """Gauss integration on each moving interval, breaking at every fan boundary."""
    left, right = center - width / 2, center + width / 2
    if case == "wave":
        values = wave(center[:, None] + width[:, None] * NODES / 2, time)
        return np.sum(values * WEIGHTS, axis=-1) / 2
    require(left.min() > -0.1 and right.max() < 1.1, "fan image inventory")
    breaks = np.r_[0.75 + time * EDGES, 0.25 - time * EDGES]
    knots = np.sort(np.column_stack((left, right, np.clip(breaks, left[:, None], right[:, None]))))
    a, b = knots[:, :-1], knots[:, 1:]
    sample = (a + b)[..., None] / 2 + (b - a)[..., None] * NODES / 2
    values = np.sum(sod(sample, time) * WEIGHTS, axis=-1)
    return ((b - a) * values).sum(axis=1) / (2 * width)


def load(path, case, n):
    raw = gzip.decompress(path.read_bytes())
    # One row per saved plane and one audit per step. No discarded rows.
    cells, audit = [], []
    for line in raw.splitlines():
        key, payload = line.split(b" ", 1)
        require(key in (b"cell", b"audit"), "unrecognized record")
        (cells if key == b"cell" else audit).append(payload)
    frames = np.loadtxt(io.BytesIO(b"\n".join(cells))).reshape(33, n, 9)
    audit = np.loadtxt(io.BytesIO(b"\n".join(audit)))
    steps = 8 * n
    require(np.isfinite(frames).all() and np.isfinite(audit).all(), "nonfinite trace")
    require(audit.shape == (steps, 10) and np.array_equal(audit[:, 0], np.arange(1, steps + 1))
            and np.all(audit[:, 1] == audit[:, 0] * END[case] / steps), "incomplete step audit")
    require(np.all(audit[:, 2:4] > 0) and np.all(audit[:, 4:] >= 0)
            and np.max(audit[:, 4:]) <= 1e-10, "stage or budget failure")
    require(np.all(frames[:, :, 0] == np.arange(33)[:, None] * (steps // 32))
            and np.all(frames[:, :, 1] == frames[:, :, 0] * END[case] / steps)
            and np.all(frames[:, :, 2] == np.arange(n)), "frame or plane inventory")
    x, center, width, rho, pressure = frames[:, :, 3:8].transpose(2, 0, 1)
    require(np.min(width) > 0 and np.min(rho) > 0 and np.min(pressure) > 0, "positive cells")
    # Recover the periodic Voronoi faces from adjacent generators independently.
    right = (x + np.roll(x, -1, axis=1)) / 2
    right[:, -1] += 0.5
    left = np.roll(right, 1, axis=1)
    left[:, 0] -= 1
    require(np.max(np.abs(center - (right + left) / 2)) < 2e-13
            and np.max(np.abs(width - (right - left))) < 2e-13
            and np.max(np.abs(width.sum(axis=1) - 1)) < 2e-13, "Voronoi face match")
    require(np.max(np.abs(x[0] - (np.arange(n) + 0.5 + 0.08*(-1.)**np.arange(n)) / n)) < 2e-13,
            "initial displacement")
    require(np.max(np.abs(rho[0] - exact_average(case, 0., center[0], width[0]))) < 1e-10,
            "initial density differs from reference")
    return frames, audit


def measure(path, case, n):
    frames, audit = load(path, case, n)
    x, center, width, rho, pressure, velocity = frames[:, :, 3:].transpose(2, 0, 1)
    time = END[case]
    exact = exact_average(case, time, center[-1], width[-1])
    target_mass = (exact * width[-1]).sum()
    mass = (rho * width).sum(axis=1)
    require(np.max(np.abs(mass - target_mass)) < 1e-10, "independent density integral")
    require(np.max(np.abs((rho * velocity * width).sum(axis=1) -
                          (rho[0] * velocity[0] * width[0]).sum())) < 1e-10, "momentum integral")
    l1 = np.dot(width[-1], np.abs(rho[-1] - exact))
    result = dict(n=n, time=time, steps=len(audit), l1=l1, relative_l1=l1/target_mass,
                  min_density=audit[:, 2].min(), min_pressure=audit[:, 3].min(),
                  max_gcl=audit[:, 4].max(), max_solve=audit[:, 5].max(),
                  mass_drift=audit[:, 6].max(), momentum_drift=audit[:, 7].max(),
                  energy_drift=audit[:, 8].max(), max_field_error=audit[:, 9].max(),
                  max_displacement=np.abs(x - x[0]).max(),
                  final_width_in_h=[n * width[-1].min(), n * width[-1].max()],
                  final_rms_offset_in_h=n * np.mean((center[-1] - x[-1])**2)**0.5)
    if case == "wave":
        # A local parabolic peak is a subcell position estimate, not the L1 test.
        imax = rho[-1].argmax()
        require(0 < imax < n - 1, "peak outside stencil")
        stencil = slice(imax - 1, imax + 2)
        a, b, d = np.polyfit(center[-1, stencil], rho[-1, stencil], 2)
        require(a < 0, "unresolved wave peak")
        result.update(peak=-b / (2*a), exact_peak=0.25 + (1 + (GAMMA+1)*0.05)*time,
                      peak_rho=d-b*b/(4*a), exact_peak_rho=(1 + (GAMMA-1)*0.05)**(2/(GAMMA-1)))
    else:
        faces = center[-1, :-1] + width[-1, :-1] / 2
        contact, shock = 0.75 + EDGES[-2:]*time
        drops = -np.diff(pressure[-1])
        valid = (faces > contact) & (faces < 1)
        require(valid.any() and drops[valid].max() > 0, "missing right shock")
        measured = faces[valid][drops[valid].argmax()]
        result.update(shock=measured, exact_shock=shock, shock_error_in_h=n*(measured-shock),
                      exact_contact=contact)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=END)
    parser.add_argument("n", type=int)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.trace, args.case, args.n), indent=2, allow_nan=False))
