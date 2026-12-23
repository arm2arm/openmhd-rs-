"""Rebuild both gauge stages of every step written by `moving-wave-ladder gauge`.

usage: check.py TRACE STEPS PROCESSES
"""
import hashlib
import math
import multiprocessing
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "alfven" / "cleaning"))
import advective  # noqa: E402
import scalar  # noqa: E402

LIMIT, JACOBIAN, ORIGIN, OFFSET, MEAN = 2e-13, 2e-12, 1e-12, 1e-12, 1e-9
WIDTHS = 2.5
HEAD, ROW = 18, 104
A, PHI = scalar.POTENTIAL, scalar.PHI
ERRORS = {"velocity": LIMIT, "jacobian": JACOBIAN, "guide": LIMIT, "distortion": LIMIT,
          "raw": LIMIT, "potential": LIMIT, "phi": LIMIT, "origin": ORIGIN, "mean": MEAN}
CONTROLS = ("no_gradient", "reverse_distortion", "transpose", "no_reference",
            "no_divergence", "no_damping")


def worst(x):
    x = float(np.max(np.abs(x)))
    if not math.isfinite(x):
        raise ValueError("nonfinite residual")
    return x


def fits(points, volume, state):
    """∇φ and div A by an SVD fit, without the solver's stencil or QR."""
    grad, div = np.empty((len(points), 3)), np.empty(len(points))
    values = np.column_stack((state[:, PHI], state[:, A]))
    for i, size in enumerate(np.cbrt(volume)):
        ids, delta, w = scalar.images(points, i, WIDTHS * size)
        x, y, z = (delta / size).T
        basis = np.column_stack((np.ones_like(x), x, y, z, x*x, x*y, x*z, y*y, y*z, z*z))
        fit, _, rank, _ = np.linalg.lstsq(
            w[:, None] * basis, w[:, None] * (values[ids] - values[i]), rcond=None)
        if rank != 10:
            raise ValueError("singular centroid fit")
        grad[i] = fit[1:4, 0] / size
        div[i] = (fit[1, 1] + fit[2, 2] + fit[3, 3]) / size
    return grad, div


def stage(place, state, rates, origin, model):
    """Errors and control signals of one stage, with its rates of A and φ."""
    points, volume = place[:, :3], place[:, 3]
    scale, guide, reference = model
    velocity, jac = advective.auxiliary(points, volume, state, origin)
    grad, div = fits(points, volume, state)
    r = rates.reshape(-1, 10, 3)
    source = grad + np.cross(velocity - reference, guide)
    distortion = -np.einsum("nij,ni->nj", jac, state[:, A])
    raw = source + distortion + r[:, 6] + r[:, 7]
    mean = volume @ state[:, scalar.FIELD] / volume.sum()
    error = dict(velocity=worst(velocity - r[:, 0]), jacobian=worst(jac - r[:, 1:4]),
                 guide=worst(source - r[:, 4]), distortion=worst(distortion - r[:, 5]),
                 raw=worst(raw - r[:, 8]), mean=worst(mean - guide) / scale)
    control = dict(
        no_gradient=worst(source - grad - r[:, 4]),
        reverse_distortion=worst(-distortion - r[:, 5]),
        transpose=worst(-np.einsum("nji,ni->nj", jac, state[:, A]) - r[:, 5]),
        no_reference=worst(grad + np.cross(velocity, guide) - r[:, 4]))
    bulk = volume @ (state[:, 1:4] / state[:, :1]) / volume.sum()
    return error, control, raw, scalar.source(volume, state, div), bulk


def step(job):
    head, rows, model = job
    index, time, dt = head[:3]
    origin, origin_star, origin_end, offset_star, offset_end = head[3:].reshape(5, 3)
    old_place, end_place = rows[:, :4], rows[:, 4+12+30:4+12+30+4]
    old, first = rows[:, 4:16], rows[:, 16:46]
    star, end, second = rows[:, 50:62], rows[:, 62:74], rows[:, 74:104]
    e0, c0, raw0, (phi0, _, _, _), bulk0 = stage(old_place, old, first, origin, model)
    e1, c1, raw1, (phi1, div1, damp1, radius1), bulk1 = stage(
        end_place, star, second, origin_star, model)
    error = {k: max(e0[k], e1[k]) for k in e0}
    volume = end_place[:, 3]
    mean = volume @ end[:, scalar.FIELD] / volume.sum()
    error["mean"] = max(error["mean"], worst(mean - model[1]) / model[0])
    z0, z1 = first[:, 27:30], second[:, 27:30]
    euler = old[:, A] + dt*raw0 + z0
    heun = old[:, A] + .5*dt*(raw0 + raw1) + .5*z0 + z1
    error["potential"] = max(worst(euler - star[:, A]), worst(heun - end[:, A]))

    def corrected(rate):
        return worst(end[:, PHI] - (old[:, PHI] + .5*dt*(phi0 + rate)))

    error["phi"] = max(worst(star[:, PHI] - (old[:, PHI] + dt*phi0)), corrected(phi1))

    def away(a, b):
        return worst((a - b) - np.rint(a - b))

    error["origin"] = max(away(origin_star, origin + dt*bulk0),
                          away(origin_end, origin + .5*dt*(bulk0 + bulk1)))
    control = {k: min(c0[k], c1[k]) for k in c0}
    # φ vanishes at the first opening stage.
    if index == 0:
        control["no_gradient"] = c1["no_gradient"]
    control["no_divergence"] = corrected(-damp1/radius1)
    control["no_damping"] = corrected(div1)
    return dict(index=int(index), time=time, dt=dt, error=error, control=control,
                offset=[offset_star, offset_end],
                join=(digest(old_place, old, origin), digest(end_place, end, origin_end)))


def digest(*parts):
    return hashlib.sha256(b"".join(p.tobytes() for p in parts)).digest()


def records(path):
    with open(path, "rb") as f:
        if f.read(8) != b"OMHDGAU1":
            raise ValueError("not a gauge record")
        header = np.frombuffer(f.read(64), "<f8")
        n, model = int(header[0]), (header[1], header[2:5], header[5:8])
        yield n, model
        while body := f.read(8*HEAD):
            rows = f.read(8*ROW*n)
            if len(body) != 8*HEAD or len(rows) != 8*ROW*n:
                raise ValueError("truncated gauge record")
            yield np.frombuffer(body, "<f8"), np.frombuffer(rows, "<f8").reshape(n, ROW), model


def main(path, expected, processes):
    stream = records(path)
    n, (scale, guide, reference) = next(stream)
    constant = np.cross(reference, guide)
    boosted = bool(np.any(np.abs(constant) > 1e-12))
    errors, controls = dict.fromkeys(ERRORS, 0.), dict.fromkeys(CONTROLS, math.inf)
    count, clock, offset, previous = 0, 0., [], None
    with multiprocessing.Pool(processes) as pool:
        for row in pool.imap(step, stream):
            start = row["time"]
            if row["index"] != count or abs(start - clock) > 1e-15:
                raise ValueError("steps are not contiguous")
            if previous not in (None, row["join"][0]):
                raise ValueError("a step does not start from the last accepted state")
            previous = row["join"][1]
            clock = start + row["dt"]
            count += 1
            for k, v in row["error"].items():
                errors[k] = max(errors[k], v)
            for k, v in row["control"].items():
                controls[k] = min(controls[k], v)
            offset += [worst(q - clock*constant) for q in row["offset"]]
    size = max(worst(clock*constant), 1e-300) if boosted else 1.
    errors["offset"] = max(offset) / size
    limits = {**ERRORS, "offset": OFFSET}
    passed = count == expected
    print(f"CASE cells={n} steps={count} time={clock:.17e} boosted={int(boosted)}")
    for k, limit in limits.items():
        good = errors[k] <= limit
        passed &= good
        print(f"ERROR {k} {errors[k]:.3e} {limit:.0e} {'pass' if good else 'FAIL'}")
    for k, v in controls.items():
        if k == "no_reference" and not boosted:
            print(f"CONTROL {k} {v:.3e} - absent")
            continue
        floor = 10*(ERRORS["phi"] if k in ("no_divergence", "no_damping") else LIMIT)
        good = v > floor
        passed &= good
        print(f"CONTROL {k} {v:.3e} {floor:.0e} {'detected' if good else 'MISSED'}")
    print("RESULT", "pass" if passed else "FAIL")
    return passed


if __name__ == "__main__":
    sys.exit(not main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
