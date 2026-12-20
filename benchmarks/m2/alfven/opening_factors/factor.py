"""Factor the B01 opening in units of the transverse magnetic amplitude."""

import cmath
from collections import namedtuple
import gzip
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import sys

from fourier_cell import cross, dot, minus
from oblique_wave import AMPLITUDE, E1, E2, K, LENGTH


REF = Path(__file__).resolve().parents[4] / "tests/reference/m2c_oblique_wave"
WAVES = "b01-errors-w52-20261215"
PINS = {
    WAVES + "/verification.json": "7793c1adab5299c9f62dfa1d915d564740c8f968fbe6b9e901dda285ee692af9",
    "split-projection-20261215/summary.json": "2729996b37bbefe2a7f5d6611545e9b2000c45debd3d645b6fb1b3d2570f3768",
    "split-symbol-20261215/response.json": "c171fc267b8a7cc81f6e83e2bbd4c3822eb56e38bf062f90970e5dda3779d77e",
}
LIMIT = 2.e-11  # verify_split_symbol.py
N = 8
AXES = range(3)
Q = tuple(math.tau * k / N for k in K)
PHASES = tuple(cmath.exp(1j * math.tau * i / N) for i in range(N))
SINC = tuple(math.sin(q / 2) / (q / 2) for q in Q)
POINT = tuple(complex(v, -u) for u, v in zip(E1, E2))
POTENTIAL = tuple(b / (math.tau * LENGTH) for b in POINT)
TARGET = tuple(b * math.prod(SINC) for b in POINT)
Jet = namedtuple("Jet", "value gradient diagonal mixed")  # x^2 coefficient = Hxx/2


def check(ok, label):
    if not ok:
        raise ValueError(label)


def close(x, y, label):
    check(abs(x - y) <= LIMIT, label)
    return x - y


def average(values):
    return math.fsum(values) / N


def physical(z, v):
    return tuple((z * x).real for x in v)


def l1(v):
    return average(math.hypot(*physical(z, v)) for z in PHASES)


# Symmetry diagonalizes the fit apart from the constant and radial columns.
WEIGHT = {r: (16 - dot(r, r))**4 for r in product(range(-3, 4), repeat=3) if dot(r, r) < 16}
W = sum(WEIGHT.values())
M2 = sum(w * r[0]**2 for r, w in WEIGHT.items())
M4 = sum(w * r[0]**4 for r, w in WEIGHT.items())
M22 = sum(w * r[0]**2 * r[1]**2 for r, w in WEIGHT.items())
MU = 3 * M2 / W
VAR = math.fsum(w * (dot(r, r) - MU)**2 for r, w in WEIGHT.items())


def fit(sample):
    data = [(r, w * sample(r)) for r, w in WEIGHT.items()]

    def moment(column):
        values = [column(r) * v for r, v in data]
        return complex(math.fsum(v.real for v in values), math.fsum(v.imag for v in values))

    radial = moment(lambda r: dot(r, r) - MU) / VAR
    intercept = moment(lambda r: 1) / W - MU * radial
    gradient = tuple(moment(lambda r: r[j]) / M2 for j in AXES)
    diagonal = tuple(radial + moment(lambda r: r[j]**2 - dot(r, r) / 3) / (M4 - M22)
                     for j in AXES)
    mixed = tuple(moment(lambda r: r[j] * r[k]) / M22 for j, k in ((0, 1), (0, 2), (1, 2)))
    return Jet(intercept, gradient, diagonal, mixed)


def owner(jet, j, sign):
    # All mixed monomials average to zero on a centred square.
    tangential = sum(jet.diagonal[k] for k in AXES if k != j)
    return jet.value + sign * jet.gradient[j] / 2 + jet.diagonal[j] / 4 + tangential / 12


def shared(jet, j, sign):
    neighbour = cmath.exp(1j * sign * Q[j])
    return (owner(jet, j, sign) + neighbour * owner(jet, j, -sign)) / 2


def derivative(face):
    return tuple(N * (face(j, 1) - face(j, -1)) for j in AXES)


def terms(jet):
    """Expand the shared derivative before applying the cross product."""
    s = tuple(1j * N * math.sin(q) for q in Q)
    return {
        "intercept": tuple(x * jet.value for x in s),
        "gradient": tuple(N * (1 - math.cos(q)) * g / 2 for q, g in zip(Q, jet.gradient)),
        "normal": tuple(x * h / 4 for x, h in zip(s, jet.diagonal)),
        "transverse": tuple(x * (sum(jet.diagonal) - h) / 12 for x, h in zip(s, jet.diagonal)),
    }


def decompose(error, parts):
    """Signed projections are additive, unlike norms of the parts."""
    total = l1(error)
    for i in AXES:
        close(sum(v[i] for v in parts.values()), error[i], "field closure")
    rows = {}
    for key, part in parts.items():
        signed = average(dot(physical(z, part), physical(z, error)) / math.hypot(*physical(z, error))
                         for z in PHASES)
        rows[key] = dict(L1=l1(part), signed=signed, share=signed / total)
    residual = close(math.fsum(row["signed"] for row in rows.values()), total, "L1 closure")
    return dict(terms=rows, residual=residual)


def project(field, d, screen):
    # Two screened solves reduce the transverse residual by this common factor.
    square = dot(d, d)
    gain = 1 - (screen / (screen + square))**2
    delta = minus(TARGET, field)
    along = dot(d, delta) / square
    return tuple(b + gain * (v - along * x) for b, v, x in zip(field, delta, d))


def factors(screen):
    jet = fit(lambda r: PHASES[dot(K, r) % N])
    taylor = Jet(1, tuple(1j * q for q in Q), tuple(-q*q/2 for q in Q),
                 (-Q[0]*Q[1], -Q[0]*Q[2], -Q[1]*Q[2]))
    exact = tuple(math.prod(SINC[k] for k in AXES if k != j) for j in AXES)
    exact_d = derivative(lambda j, sign: cmath.exp(sign * 0.5j * Q[j]) * exact[j])
    for b, t in zip(cross(exact_d, POTENTIAL), TARGET):
        close(b, t, "analytic cube Stokes identity")

    shared_d = derivative(lambda j, sign: shared(jet, j, sign))
    d = tuple(v.imag for v in shared_d)
    unshared = cross(derivative(lambda j, sign: owner(jet, j, sign)), POTENTIAL)
    applied = cross(shared_d, POTENTIAL)
    ideal = cross(derivative(lambda j, sign: shared(taylor, j, sign)), POTENTIAL)
    projected = project(applied, d, screen)
    expanded = terms(jet)
    axes = {}
    for j, name in enumerate("xyz"):
        close(shared_d[j], sum(row[j] for row in expanded.values()), "expanded shared derivative")
        close(shared_d[j].real, 0, "odd derivative")
        trace = shared(jet, j, 1) * cmath.exp(-0.5j * Q[j])
        close(trace.imag, 0, "even shared trace in face coordinates")
        axes[name] = dict(owner_gradient_over_exact=jet.gradient[j].imag / Q[j],
                          exact_face_mean=exact[j], shared_face_mean=trace.real,
                          derivative_terms={k: v[j].imag for k, v in expanded.items()})
    error = minus(applied, TARGET)
    path = dict(point_minus_target=minus(POINT, TARGET), owner_minus_point=minus(unshared, POINT),
                shared_minus_owner=minus(applied, unshared))
    held = {"taylor_minus_target": minus(ideal, TARGET)}
    for key, value in terms(taylor).items():
        held["fit_minus_taylor_" + key] = cross(minus(expanded[key], value), POTENTIAL)
    magnetic = dict(point=POINT, owner=unshared, shared_taylor=ideal,
                    original=applied, projected=projected)
    losses = {name: l1(minus(v, TARGET)) for name, v in magnetic.items()}
    return dict(cells=N**3, samples=len(WEIGHT), amplitude=AMPLITUDE, target_L1=l1(TARGET),
                original_L1=l1(applied), original_error_to_point_L1=l1(minus(applied, POINT)),
                fitted_intercept=jet.value.real, derivative=d, axes=axes, diagonal_from_symbol=screen,
                magnetic_error=losses, projection_change=losses["projected"] - losses["original"],
                owner_path=decompose(error, path), shared_path=decompose(error, held),
                shared_fit_minus_taylor_L1=l1(minus(applied, ideal)))


def pinned(path, expected):
    raw = (REF / path).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == expected, "reference digest " + path)
    return json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)


def report():
    waves, pilot, symbol = (pinned(path, sha) for path, sha in PINS.items())
    check(symbol["passed"] and pilot["source"] == symbol["source"]
          and symbol["stage"] == "initial" and symbol["summary_sha256"] in PINS.values(),
          "matched native controls")
    prediction, = (r for r in symbol["predictions"] if (r["n"], r["radius"]) == (N, "4"))
    result = factors(prediction["diagonal"])
    check(result["samples"] == prediction["samples"], "four-width support")
    delta = [close(x, y, "symbol derivative") for x, y in zip(result["derivative"], prediction["derivative"])]
    losses = result["magnetic_error"]
    symbol_delta = {arm: close(losses[arm], prediction["responses"][arm]["L1_over_amplitude"], arm)
                    for arm in ("original", "projected")}
    frames = {}
    for wave, frame in product(("standing", "travelling"), range(3)):
        label = f"{wave}-{frame}"
        data = pinned(f"{WAVES}/{label}.json.gz", waves["files"][label]["sha256"])[0]
        w1 = data["before"]
        check((data["window"], w1["step"], w1["time"], w1["cells"], w1["faces"], w1["volume"])
              == (1, 0, 0., N**3, 3 * N**3, 1.), "active opening cubes")
        active = w1["B_L1_over_amplitude"]
        check(active == waves["frames"][label]["initial"], "W1 measured L1")
        close(w1["A_L1"], 0, "sampled potential at centroid")
        native = {arm: pilot["pairs"][label][arm]["initial"]["B_L1_over_amplitude"]
                  for arm in ("original", "projected")}
        pilot_delta = {arm: close(losses[arm], b, label + " " + arm) for arm, b in native.items()}
        frames[label] = dict(W1_A_L1=w1["A_L1"], W1=active, native=native,
                             minus_W1=close(losses["original"], active, label + " W1"),
                             minus_native=pilot_delta)
    return dict(inputs=PINS, frames=frames, minus_symbol=dict(derivative=delta, magnetic_error=symbol_delta),
                factors=result)


if __name__ == "__main__":
    print(json.dumps(report(), allow_nan=False, sort_keys=True, indent=2))
