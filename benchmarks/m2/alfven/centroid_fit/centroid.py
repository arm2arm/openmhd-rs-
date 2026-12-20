"""Constrain the four-width quadratic to its own B01 centroid sample."""

from collections import defaultdict
from fractions import Fraction
from itertools import product
import json
import math

from cartesian_opening import BOOSTS
from oblique_wave import AMPLITUDE, GAMMA, GUIDE, K, primitive
from opening_divergence import bounds, diagnostics, divergence, fields, mean, pilot_check
from opening_factors import factor as f
from split_symbol import basis, solve


N = f.N
PIN = "55ceb28faa0dc2eed94641368285dea6687c2584cbebec6c872e4398dd8d47d3"
ORIGIN = (0, 0, 0)
FACE = (1, Fraction(1, 2), 0, 0, Fraction(1, 4), Fraction(1, 12), Fraction(1, 12), 0, 0, 0)


def owner_rows():
    """Solve for the positive x owner mean. Check the identity on every input."""
    cols = list(zip(*(basis(r) for r in f.WEIGHT)))
    gram = [[sum(w*x*y for w, x, y in zip(f.WEIGHT.values(), a, b)) for a in cols] for b in cols]

    def row(target, start):
        coefficients = solve([x[start:] for x in gram[start:]], target[start:])
        return {r: w * f.dot(coefficients, basis(r)[start:]) for r, w in f.WEIGHT.items()}

    free = row(FACE, 0)
    intercept = row(basis(ORIGIN), 0)
    constrained = row(FACE, 1)
    # Fit the other nine columns to u(r) - u(0), then restore u(0).
    constrained[ORIGIN] += 1 - sum(constrained.values())
    alpha = 1 - Fraction(5 * f.M2, 12 * (f.M4 + 2*f.M22))
    for r in f.WEIGHT:
        f.check(constrained[r] - free[r] == alpha * (int(r == ORIGIN) - intercept[r]),
                "exact change of the owner face row")
    for weights in (free, constrained):
        f.check(tuple(f.dot(weights.values(), col) for col in cols) == FACE, "quadratic moments")
    return alpha, free, constrained


def paired(row, axis):
    """Build the shared positive face from two independently oriented owner rows."""
    face = defaultdict(Fraction)
    for (x, y, z), w in row.items():
        for offset in ((x, y, z), (1-x, y, z)):
            r = tuple(offset[(i-axis) % 3] for i in f.AXES)
            face[r] += w / 2
    f.check(sum(face.values()) == 1, "constant trace")
    return dict(face)


def symbol(alpha):
    jet = f.fit(lambda r: f.PHASES[f.dot(K, r) % N])
    f.close(jet.value.imag, 0, "real intercept symbol")
    response = float(alpha) * (1 - jet.value.real)
    original = f.derivative(lambda j, sign: f.shared(jet, j, sign))
    correction = tuple(1j * N * math.sin(q) * response for q in f.Q)
    d = tuple(u + v for u, v in zip(original, correction))
    mode = f.cross(d, f.POTENTIAL)
    field = [tuple(g + AMPLITUDE * b for g, b in zip(GUIDE, f.physical(z, mode))) for z in f.PHASES]
    return response, tuple(x.imag for x in d), field


def gas(target, field):
    """Keep the original conserved integrals and close pressure using the new B."""
    records = {}
    for (wave, parallel), (frame, boost) in product((("standing", 1), ("travelling", 0)), enumerate(BOOSTS)):
        base = tuple(parallel * g + v for g, v in zip(GUIDE, boost))
        energy = primitive(1., 0., parallel)["energy_density"]
        baseline = (1., *base, energy + f.dot(boost, boost)/2 + parallel*f.dot(GUIDE, boost))
        pressure, rows = [], []
        for t, b in zip(target, field):
            v = tuple(x + y for x, y in zip(base, f.minus(t, GUIDE)))
            e = baseline[4] + f.dot(boost, f.minus(t, GUIDE))
            rows.append((1., *v, e))
            pressure.append((GAMMA - 1) * (e - (f.dot(b, b) + f.dot(v, v))/2))
        budget = math.dist(tuple(mean(col) for col in zip(*rows)), baseline)
        f.check(budget <= 1.e-10 and min(pressure) > 0, "conserved gas and positive pressure")
        records[f"{wave}-{frame}"] = dict(minimum_pressure=min(pressure), gas_budget=budget)
    return records


def report():
    archive = f.pinned("opening-divergence-20261220/diagnosis.json", PIN)
    prior, = (r for r in archive["grids"] if r["n"] == N)
    alpha, free, constrained = owner_rows()
    response, d, field = symbol(alpha)
    samples = fields(N)
    samples["constrained"] = field
    signed = {k: divergence(v) for k, v in samples.items()}
    metrics = {k: diagnostics(samples["analytic"], v, signed["analytic"], signed[k])
               for k, v in samples.items() if k != "analytic"}
    pilot_check(None, samples, signed, metrics)
    for key, saved in prior["methods"].items():
        measured = metrics[key]
        f.close(measured["L1_over_amplitude"], saved["L1_over_amplitude"], "pilot error")
        for op, row in saved["divergence_rms"].items():
            f.close(measured["divergence_rms"][op]["raw"], row["raw"], "pilot RMS")

    delta = {op: f.minus(v, signed["original"][op]) for op, v in signed["constrained"].items()}
    for op in ("cell_ls", "face_mean"):
        f.close(max(map(abs, delta[op])), 0, "signed invariance " + op)
    drift = math.dist(tuple(mean(col) for col in zip(*field)), GUIDE) / math.hypot(1., AMPLITUDE)
    f.check(drift <= 1.e-9, "preserved mean")

    cap = prior["methods"]["original"]["divergence_rms"]["face_mean"]["raw"]
    bound = bounds(samples["analytic"], samples["compact"], cap)
    floor = bound["min_L1_bound_over_amplitude"]
    loss = metrics["constrained"]["L1_over_amplitude"]
    f.check(loss >= floor - f.LIMIT, "arithmetic-face lower bound")
    return dict(n=N, samples=len(constrained), phase_count=N, pilot_sha256=archive["summary_sha256"],
                diagnosis_sha256=PIN, owner_shift_factor=str(alpha), face_shift_symbol=response,
                derivative=d, signed_delta=delta, signed_original=signed["original"],
                signed_constrained=signed["constrained"], scaled_mean_drift=drift,
                owner_row_L1=dict(original=float(sum(map(abs, free.values()))),
                                  constrained=float(sum(map(abs, constrained.values())))),
                gas=gas(samples["analytic"], field), metrics=metrics, original_face_mean_cap=cap,
                fixed_cap_bound=bound, fixed_cap_excludes_compact=floor > metrics["compact"]["L1_over_amplitude"],
                lower_than_both=loss < min(metrics[k]["L1_over_amplitude"] for k in ("original", "compact")))


if __name__ == "__main__":
    print(json.dumps(report(), allow_nan=False, sort_keys=True, indent=2))
