"""Independent B01 divergence replay and accuracy bounds at the Cartesian opening."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from compact_divergence import ARCHIVE, DIGEST, vector
from oblique_wave import AMPLITUDE, GUIDE, K, dot
from split_symbol import RADII, SIZES, curl, modes, physical, require
from verify_split_symbol import LIMIT, SUMMARY


PILOTS = ((ARCHIVE.parent.parent / "split-projection-20261215/summary.json", SUMMARY),
          (ARCHIVE, DIGEST))
OPERATORS = ("cell_ls", "face_mean", "face_limited")


def mean(values):
    return math.fsum(values) / len(values)


def rms(values):
    return math.sqrt(mean([x*x for x in values]))


def fields(n):
    """Each phase represents n² cubes since k_x = 1 and sum(k)/2 is integral."""
    d, _, target, a = modes(n, RADII[0])
    dc, _, _, ac = modes(n, RADII[1])
    coefficients = dict(analytic=target, original=curl(d, a["original"]),
                        projected=curl(d, a["projected"]), compact=curl(dc, ac["projected"]))
    return {name: [tuple(g+x for g, x in zip(GUIDE, physical(mode, i/n))) for i in range(n)]
            for name, mode in coefficients.items()}


def limited_offset(q, i, step):
    """Limited displacement from centre to positive face for one field component."""
    # The six equal-area neighbours give centred differences. One limiter
    # applies in all directions, so the largest slope uses both margins.
    n = len(q)
    neighbours = [q[(i+j) % n] for k in K for j in (k, -k)]
    peak = max(abs(q[(i+k) % n]-q[i-k]) for k in K) / 4
    margin = max(0., min(max(neighbours)-q[i], q[i]-min(neighbours)))
    alpha = min(1., margin/peak) if peak else 1.
    return alpha * (q[(i+step) % n]-q[i-step]) / 4


def divergence(field):
    """Trace the cell fit and difference each complete set of positive face fluxes."""
    n = len(field)
    out = {op: [0.]*n for op in OPERATORS}
    for q, step in zip(zip(*field), K):
        shift = [limited_offset(q, i, step) for i in range(n)]
        for i in range(n):
            j = (i+step) % n
            out["cell_ls"][i] += n*(q[j]-q[i-step])/2
            face = (q[i]+q[j])/2
            limited = face + (shift[i]-shift[j])/2
            for op, value in (("face_mean", face), ("face_limited", limited)):
                out[op][i] += n*value
                out[op][j] -= n*value
    for series in out.values():
        require(abs(mean(series)) <= LIMIT, "periodic closure")
    require(max(abs(x-y) for x, y in zip(out["cell_ls"], out["face_mean"])) <= LIMIT,
            "centred derivative identity")
    return out


def bounds(target, candidate, budget):
    """Use D*phi to bound vector L1 and L2 for any field with ||DB||₂ <= budget."""
    n = len(target)
    dt = divergence(target)["face_mean"]
    sigma = rms(dt)
    require(sigma > 0 and math.isfinite(budget) and budget >= 0, "nonzero reference and valid budget")
    phi = [x/sigma for x in dt]
    adj = [tuple(n*(phi[i-k]-phi[(i+k) % n])/2 for k in K) for i in range(n)]
    lengths = [math.hypot(*v) for v in adj]
    peak, scale = max(lengths), rms(lengths)
    # The exact circular cell means have Fourier multiplier prod(sinc).
    q = [n*math.sin(math.tau*k/n) for k in K]
    sinc = math.prod(math.sin(x)/x for x in (math.pi*k/n for k in K))
    transverse = math.dist(q, [dot(q, GUIDE)*g for g in GUIDE])
    require(abs(scale-math.hypot(*q)) <= LIMIT and
            abs(sigma-AMPLITUDE*sinc*transverse/math.sqrt(2)) <= LIMIT, "centred symbol")
    gap = max(0., sigma-budget)
    # Extremizer in the space of all cell fields. It need not be a discrete curl.
    witness = [tuple(x-gap*y/scale**2 for x, y in zip(t, a)) for t, a in zip(target, adj)]

    def check(field):
        db = divergence(field)["face_mean"]
        penalty = mean([dot(a, b) for a, b in zip(adj, field)])
        distance = [math.dist(t, b) for t, b in zip(target, field)]
        require(abs(penalty-mean([x*y for x, y in zip(phi, db)])) <= LIMIT, "periodic adjoint")
        require(rms(db)+peak*mean(distance) >= sigma-LIMIT, "L1 lower bound")
        return rms(db), distance

    witness_rms, distance = check(witness)
    require(abs(witness_rms-min(budget, sigma)) <= LIMIT and abs(rms(distance)-gap/scale) <= LIMIT,
            "attainable RMS bound")
    _, errors = check(candidate)
    return dict(adjoint_peak=peak, adjoint_rms=scale,
                min_L1_bound_over_amplitude=gap/(peak*AMPLITUDE),
                min_rms_over_amplitude=gap/(scale*AMPLITUDE),
                min_face_mean_bound_at_compact_L1=max(0., sigma-peak*mean(errors)))


def diagnostics(target, field, exact, computed):
    records = {}
    for op in OPERATORS:
        # In particular, do not apply the nonlinear limiter to the error field.
        base, native = exact[op], computed[op]
        residual = [x-y for x, y in zip(native, base)]
        cross = 2*mean([x*y for x, y in zip(base, residual)])
        require(abs(rms(native)**2-rms(base)**2-rms(residual)**2-cross) <= LIMIT, "RMS decomposition")
        records[op] = dict(raw=rms(native), difference=rms(residual), twice_cross=cross)
    return dict(L1_over_amplitude=mean([math.dist(x, y) for x, y in zip(target, field)]) / AMPLITUDE,
                divergence_rms=records)


def check_cells(raw, record, field, exact, signed):
    require(len(raw) == record["native_bytes"] and hashlib.sha256(raw).hexdigest() == record["raw_sha256"],
            "registered raw stream")
    cells = set()
    maxima = {op: 0. for op in OPERATORS}
    opening, end, _ = raw.partition(b"\nEND_SNAPSHOT 0\n")
    require(end, "opening terminator")
    for line in opening.splitlines():
        if not line.startswith(b"CELL "):
            continue
        row = line.split()
        require(len(row) == 40 and row[2:5] == [b"0"]*3, "cell layout")
        z = vector(row[5:])
        position = z[:3]
        require(position not in cells and all(0 < x < 1 and x*16 % 2 == 1 for x in position)
                and z[3:7] == (0., 0., 0., 1/512), "opening cubes")
        cells.add(position)
        i = int(8*dot(K, position)) % 8
        require(math.dist(field[i], z[16:19]) <= LIMIT and math.dist(exact[i], z[26:29]) <= LIMIT,
                "opening magnetic samples")
        for op, value in zip(OPERATORS, z[32:35]):
            maxima[op] = max(maxima[op], abs(value-signed[op][i]))
    require(len(cells) == 512 and max(maxima.values()) <= LIMIT, "signed divergence replay")
    return maxima


def pilot_check(paths, samples, signed, metrics):
    traces = {}
    maxima = {op: 0. for op in OPERATORS}
    for index, (archive, digest) in enumerate(PILOTS):
        data = archive.read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, "registered summary")
        pilot = json.loads(data)
        for pair, row in pilot["pairs"].items():
            for arm in pilot["modes"]:
                record, estimate = row[arm], metrics[arm]
                initial = record["initial"]
                key = f"{arm}-{pair}"
                require(traces.setdefault(key, record["raw_sha256"]) == record["raw_sha256"],
                        "same projected traces")
                require(abs(estimate["L1_over_amplitude"]-initial["B_L1_over_amplitude"]) <= LIMIT,
                        "native L1")
                for op, values in estimate["divergence_rms"].items():
                    require(abs(values["raw"]-initial["divergence_rms"][op]) <= LIMIT, "native RMS "+op)
                if paths:
                    raw = (paths[index]/key/"stdout.raw").read_bytes()
                    errors = check_cells(raw, record, samples[arm], samples["analytic"], signed[arm])
                    maxima = {op: max(maxima[op], errors[op]) for op in OPERATORS}
    require(len(traces) == 18, "two waves in three frames and three opening methods")
    return maxima if paths else None


def report(paths=None):
    rows = []
    for n in SIZES:
        samples = fields(n)
        signed = {arm: divergence(field) for arm, field in samples.items()}
        metrics = {arm: diagnostics(samples["analytic"], samples[arm], signed["analytic"], signed[arm])
                   for arm in ("original", "projected", "compact")}
        if n == 8:
            errors = pilot_check(paths, samples, signed, metrics)
        budget = metrics["projected"]["divergence_rms"]["face_mean"]["raw"]
        rows.append(dict(n=n, analytic_rms={op: rms(v) for op, v in signed["analytic"].items()},
                         methods=metrics, bounds=bounds(samples["analytic"], samples["compact"], budget)))
    return dict(schema="m2c-opening-divergence-v1", stage="initial", whole_C02=False,
                summary_sha256=[digest for _, digest in PILOTS], grids=rows, max_cell_errors=errors)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_pilot", type=Path)
    parser.add_argument("compact_pilot", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = report((args.original_pilot, args.compact_pilot))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
