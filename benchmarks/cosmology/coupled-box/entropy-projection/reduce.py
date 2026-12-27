#!/usr/bin/env python3
"""Attribute the first paired entropy change using saved rows and initial Euler fluxes."""

import hashlib
import json
import math
from pathlib import Path
import sys

import numpy as np


BOX = Path(__file__).resolve().parents[1]
PAIR = BOX / "paired-impulse"
sys.path[:0] = [str(PAIR), str(BOX / "slurm")]
import check as paired
from review_local import GAMMA, field, require, spline_modes


MEAN = 0.16 * 3 / (8 * math.pi)
D = 0.25 / 0.4
K0 = 0.018 ** 2 / (GAMMA * MEAN ** (GAMMA - 1))


def initial(n, order):
    """Instantaneous smooth Euler fluxes on the given Eulerian intervals."""
    edges = np.arange(n + 1) / n
    lo, hi = np.zeros_like(edges), np.ones_like(edges)
    for _ in range(60):
        label = (lo + hi) / 2
        left = label + D * np.sin(math.tau * label) / math.tau < edges
        lo, hi = np.where(left, label, lo), np.where(left, hi, label)
    label = (lo + hi) / 2
    label[[0, n // 2, n]] = [0., 0.5, 1.]

    def point(u):
        grad = D * np.cos(math.tau * u)
        density = MEAN / (1 + grad)
        q = 0.5 * D * np.sin(math.tau * u) / math.tau
        return density, q, K0 * density ** GAMMA, 0.5 * grad

    rho, q, p, _ = point(label)
    fm, fp = rho * q, rho * q ** 2 + p
    fe = q * (0.5 * rho * q ** 2 + GAMMA * p / (GAMMA - 1))
    # In label coordinates rho dx = mean du. The pressure work is ∫p dq.
    nodes, weights = np.polynomial.legendre.leggauss(order)
    half = np.diff(label)[:, None] / 2
    density, speed, pressure, dq = point(label[:-1, None] + half * (1 + nodes))

    def integral(values):
        return np.sum(half * weights * values, axis=1)

    m = MEAN * np.diff(label)
    u = MEAN * integral(speed) / m
    cell_p = K0 * (m * n) ** GAMMA
    heat = cell_p / (n * (GAMMA - 1))
    h = GAMMA * heat / m
    spread = 0.5 * MEAN * integral((speed - u[:, None]) ** 2)
    convexity = MEAN * integral(pressure / density) / (GAMMA - 1) - heat
    require(min(spread.min(), convexity.min()) > 0, "subcell energy sign")

    # Differentiate the two nonnegative excess energies separately. Their
    # rates need not be positive. The pressure work cancels in their sum.
    dm, dp, de = (-np.diff(f) for f in (fm, fp, fe))
    pressure_work = integral(pressure * dq)
    variance_rate = (-np.diff(q * (0.5 * rho * q ** 2 + p)) + pressure_work
                     - u * dp + 0.5 * u ** 2 * dm)
    convexity_rate = -np.diff(p * q) / (GAMMA - 1) - pressure_work - h * dm
    tangent = de - u * dp + (0.5 * u ** 2 - h) * dm
    require(np.max(abs((variance_rate + convexity_rate - tangent) / heat)) < 1e-10,
            "Euler projection identity")
    return dict(m=m, q=u, p=cell_p, dm=dm, dp=dp, de=de, heat=heat, h=h,
                spread=spread / heat, convexity=convexity / heat,
                variance_rate=variance_rate / heat, convexity_rate=convexity_rate / heat)


def hydro(reference, n, modes, spline):
    """Undo the two actual layer kicks from the *unpaired* archive."""
    start, stop = reference
    a, b = start["a"], stop["a"]

    def planes(key):
        return np.array([[r[f"{key}_{i}"] for i in range(n)] for r in reference])

    m0, m1 = mass = planes("rho") / n
    q0, q1 = planes("q")
    p0, p1 = planes("pressure")
    binding, volume, face = field(n, modes, spline, mass, planes("dm_x"))
    require(max(abs(binding - [start["layer_energy"], stop["layer_energy"]])) < 1e-10,
            "wrong layer potential")
    g0, g1 = n * (np.roll(face, 1, axis=1) - face)
    midpoint = (a * b) ** 0.25
    opening = 2 * (midpoint - math.sqrt(a)) * g0
    closing = 2 * (math.sqrt(b) - midpoint) * g1
    qa, qb = q0 + opening, q1 - closing
    # Reflection fixes the integration constant at the seam.
    transport = np.cumsum(m0 - m1)
    require(max(abs(transport[[-1, n // 2 - 1]])) < 1e-14
            and abs(sum(abs(transport)) - stop["mass_transport"]) < 1e-10,
            "mass transport")
    v = 0.5 * (a * volume[0] + b * volume[1])
    f = 0.5 * (a * face[0] + b * face[1])
    work = np.roll(transport, 1) * (np.roll(f, 1) - v) + transport * (v - f)
    require(abs(work.sum() - stop["gas_work"]) < 1e-10, "gravity work")
    e0 = p0 / (n * (GAMMA - 1)) + 0.5 * m0 * q0 ** 2
    e1 = p1 / (n * (GAMMA - 1)) + 0.5 * m1 * q1 ** 2
    denergy = e1 - e0 - work
    dp = m1 * qb - m0 * qa
    require(max(abs(sum(v)) for v in (m1 - m0, dp, denergy)) < 1e-12,
            "nonconservative inferred hydro increment")
    return m1, qa, qb, dp, denergy


def reduce_case(reference, saved, n, ref, modes, spline):
    start, stop = saved
    dt = stop["tau"]
    m1, qa, qb, dp, de = hydro(reference, n, modes, spline)
    m, q, heat, h = (ref[key] for key in ("m", "q", "heat", "h"))

    def planes(row, key):
        return np.array([row[f"{key}_{i}"] for i in range(n)])

    require(max(np.max(abs(planes(start, key) - values))
                for key, values in (("rho", n * m), ("q", q), ("pressure", ref["p"]))) < 1e-12,
            "initial integrals")
    # Use the saved plane means in finite differences to avoid amplifying
    # initialization and summation roundoff by subtracting nearby energies.
    m0, q0 = planes(start, "rho") / n, planes(start, "q")
    dm = m1 - m0
    ratio = (m1 / m0) ** GAMMA
    actual = planes(stop, "entropy") / planes(start, "entropy") - 1
    terms = {
        "variance": dt * ref["variance_rate"],
        "convexity": dt * ref["convexity_rate"],
        "mass": (0.5 * q ** 2 - h) * (dm - dt * ref["dm"]) / heat,
        "momentum": -q * (dp - dt * ref["dp"]) / heat,
        "energy": (de - dt * ref["de"]) / heat,
        "opening": (qa - q0) * (0.5 * (qa + q0) * dm - dp) / heat,
        "curvature": -0.5 * m1 * (qb - qa) ** 2 / heat - (ratio - 1 - GAMMA * dm / m0),
    }
    terms["normalization"] = sum(terms.values()) * (1 / ratio - 1)
    error = float(max(abs(sum(terms.values()) - actual)))
    require(error < 1e-10, f"hydro to paired entropy identity {error}")
    return dict(actual=actual, **terms), error


def review():
    modes = np.arange(1, 513)
    spline = spline_modes(modes)
    source = paired.archived()
    seals = json.loads((PAIR / "rows/provenance.json").read_text())["runs"]
    published = json.loads((PAIR / "results.json").read_text())
    output = {"cases": {}, "max_closure": 0., "mode_change": 0., "quadrature_change": 0.}
    by_clock = {}
    for case, (policy, n, count) in paired.CASES.items():
        path = PAIR / "rows" / f"{case}.csv"
        require(hashlib.sha256(path.read_bytes()).hexdigest() == seals[case]["archived_sha256"],
                "changed paired archive")
        verdict = paired.check(path, source[case], n, count)
        recorded = published[case]
        require(not verdict["physical_pass"] and not recorded["physical_pass"]
                and verdict.keys() == recorded.keys()
                and all(math.isclose(x, recorded[key], rel_tol=1e-12, abs_tol=1e-14)
                        for key, x in verdict.items()), "changed verdict")
        rows = paired.rows(path.read_text().splitlines())
        ref = initial(n, 32)
        coarse = initial(n, 16)
        dq = max(float(np.max(abs(ref[k] - coarse[k]))) for k in ref)
        output["quadrature_change"] = max(output["quadrature_change"], dq)
        full, residual = reduce_case(source[case], rows, n, ref, modes, spline)
        half, _ = reduce_case(source[case], rows, n, ref, modes[:256], spline[:256])
        change = max(float(np.max(abs(full[k] - half[k]))) for k in full)
        output["max_closure"] = max(output["max_closure"], residual)
        output["mode_change"] = max(output["mode_change"], change)
        values = full["actual"]
        require(max(abs(values - values[::-1])) < 1e-10, "reflection")
        i = int(np.argmin(values[:n // 2]))
        require(abs(values[i] + 1 - verdict["minimum_k"]) < 1e-10, "minimum plane")
        terms = {key: float(v[i]) for key, v in full.items()}
        terms["transport_difference"] = sum(terms[k] for k in ("mass", "momentum", "energy"))
        terms["finite_step"] = sum(terms[k] for k in ("opening", "curvature", "normalization"))
        output["cases"][case] = dict(plane=i, below=int(sum(values < -1e-10)),
                                     initial_variance=float(ref["spread"][i]),
                                     initial_convexity=float(ref["convexity"][i]), **terms)
        by_clock[policy, n, count] = (i, rows[1]["tau"], values[i])
    require(max(output["mode_change"], output["quadrature_change"]) < 1e-10, "reference resolution")
    for policy, n, count in by_clock:
        if count == 384:
            i, dt, change = by_clock[policy, n, count]
            j, twice, coarse = by_clock[policy, n, 192]
            require(i == j, "changed minimum between clocks")
            fine = output["cases"][f"{policy}-{n}-384"]
            base = output["cases"][f"{policy}-{n}-192"]
            fine["rate_ratio"] = float((change / dt) / (coarse / twice))
            # Fit R(t) = a t + b t² to the two transport differences.
            # Report a times the fine duration as a sensitivity diagnostic.
            r = twice / dt
            fine["leading_transport"] = (r * fine["transport_difference"]
                                         - base["transport_difference"] / r) / (r - 1)
    return output


if __name__ == "__main__":
    print(json.dumps(review(), indent=2, allow_nan=False))
