"""Check the B01 Cartesian opening against an independent harmonic response."""

import argparse
import hashlib
import json
import math
from pathlib import Path

from compact_divergence import ARCHIVE, DIGEST, vector
from oblique_wave import AMPLITUDE, GUIDE, K, LENGTH, dot, primitive
from split_symbol import RADII, TRANSVERSE, curl, physical, require, response
from verify_split_symbol import LIMIT, SUMMARY


SIZES = (8, 16, 32)
BOOSTS = ((0., 0., 0.), (2., -1., .5), (10., 7., -3.))
OPS = ("cell_ls", "face_mean", "face_limited")
ROOT = ARCHIVE.parent.parent


def symbol(n, k=K):
    """The centered phase factors of the two periodic equations."""
    theta = [math.tau*j/n for j in k]
    mid = [(15*math.cos(x/2)+math.cos(3*x/2))/(10+6*math.cos(x)) for x in theta]
    avg = [(93+27*math.cos(x))/(103+17*math.cos(x)) for x in theta]
    return tuple(2*n*math.sin(x/2)*mid[j]*avg[j-1]*avg[j-2] for j, x in enumerate(theta))


def expected(n):
    factor = math.prod(math.sin(x)/x for x in (math.pi*k/n for k in K))
    target = tuple(factor*x for x in TRANSVERSE)
    sampled = tuple(x/(math.tau*LENGTH) for x in TRANSVERSE)
    magnetic = curl(symbol(n), sampled)
    derivative = [n*math.sin(math.tau*k/n) for k in K]
    divergence = (1j*dot(derivative, magnetic),)
    return sampled, target, magnetic, divergence


def predictions(n):
    modes = expected(n)
    rows = []
    for i in range(n):
        a, t, b, d = [physical(mode, i/n) for mode in modes]
        rows.append((a, [g+x for g, x in zip(GUIDE, t)], [g+x for g, x in zip(GUIDE, b)], d[0]))
    return rows


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pilot(path, digest):
    data = path.read_bytes()
    require(sha(data) == digest, "registered B01 comparison")
    return json.loads(data)["pairs"]


def opening_inputs(directory, key, record):
    raw = (directory / f"original-{key}/stdout.raw").read_bytes()
    require(sha(raw) == record["raw_sha256"] and len(raw) == record["native_bytes"], "native control")
    cells = []
    for line in raw.splitlines():
        if line == b"END_SNAPSHOT 0":
            require(len(cells) == 512, "original opening")
            return cells
        if line.startswith(b"CELL "):
            words = line.split()
            # Owner, conserved integrals, centroid potential and exact B.
            cells.append([words[1], *words[12:20], *words[31:34]])
    raise ValueError("opening not terminated")


def review(raw, n, wave, frame, original=None):
    rows = raw.splitlines()
    require(len(rows) == 1+n**3 and rows[0] == f"cartesian-opening-v1 {n} {wave} {frame}".encode(),
            "complete case")
    table = predictions(n)
    gas, fields, div, errors = [], [], [], []
    minimum, maximum = math.inf, 0.
    parallel = int(wave == "standing")
    boost = BOOSTS[frame]
    base = [parallel*g+u for g, u in zip(GUIDE, boost)]
    energy = primitive(1., 0., parallel)["energy_density"] + dot(boost, boost)/2 + parallel*dot(GUIDE, boost)
    for i, line in enumerate(rows[1:]):
        row = line.split()
        require(len(row) == 20 and row[0] == f"{73:016x}{i:016x}".encode(), "ordered owner")
        if original is not None:
            require(row[:12] == original[i], "unchanged B01 gas, potential and target")
        values = vector(row[1:])
        q, a, t, b = [v*n**3 for v in values[:5]], values[5:8], values[8:11], values[11:14]
        rho, pressure, *d = values[14:]
        require(rho > 0 and pressure > 0, "positive state")
        point = (i//n**2, (i//n) % n, i % n)
        aa, tt, bb, dd = table[(dot(K, point)+sum(K)//2) % n]
        momentum = [u+x-g for u, x, g in zip(base, tt, GUIDE)]
        e = energy+dot(boost, [x-g for x, g in zip(tt, GUIDE)])
        recovered = (e-(dot(momentum, momentum)+dot(bb, bb))/2)*2/3
        maximum = max(maximum, math.dist(a, aa), math.dist(t, tt), math.dist(b, bb),
                      abs(d[0]-dd), abs(d[1]-dd), abs(pressure-recovered), abs(rho-1),
                      math.dist(q, [1., *momentum, e]))
        minimum = min(minimum, pressure)
        errors.append(math.dist(b, tt))
        gas.append(q)
        fields.append(b)
        div.append(d)
    require(maximum <= LIMIT, "independent cell comparison")
    def means(data):
        return [math.fsum(col)/n**3 for col in zip(*data)]

    budget = math.dist(means(gas), [1., *base, energy])
    drift = math.dist(means(fields), GUIDE)/math.hypot(1., AMPLITUDE)
    require(budget <= 1e-10 and drift <= 1e-9 and max(map(abs, means(div))) <= LIMIT, "periodic budgets")
    rms = [math.sqrt(math.fsum(x*x for x in col)/n**3) for col in zip(*div)]
    return dict(raw_sha256=sha(raw), cells=n**3, max_cell_error=maximum, minimum_pressure=minimum,
                scaled_mean_drift=drift, gas_budget=budget, divergence_rms=dict(zip(OPS, rms)),
                L1_over_amplitude=math.fsum(errors)/(n**3*AMPLITUDE)), fields


def compare(directory, originals):
    prior = pilot(ROOT / "split-projection-20261215/summary.json", SUMMARY)
    compact = pilot(ARCHIVE, DIGEST)
    cases, ladder = {}, []
    max_frame = 0.
    for n in SIZES:
        names = sorted(prior) if n == 8 else ["travelling-0"]
        for key in names:
            wave, index = key.split("-")
            original = opening_inputs(originals, key, prior[key]["original"]) if n == 8 else None
            name = f"n{n}-{key}"
            cases[name], field = review((directory / f"{name}.raw").read_bytes(), n, wave, int(index), original)
            if index == "0":
                rest = field
            else:
                max_frame = max(max_frame, max(math.dist(x, y) for x, y in zip(rest, field))/AMPLITUDE)
        require(max_frame <= 1e-8, "joint boost")
        original = response(n, RADII[0])["responses"]["original"]["L1_over_amplitude"]
        short = response(n, RADII[1])["responses"]["projected"]["L1_over_amplitude"]
        if n == 8:
            for key in names:
                for control, value in ((prior[key]["original"], original), (compact[key]["compact"], short)):
                    require(abs(control["initial"]["B_L1_over_amplitude"]-value) <= LIMIT, "pilot L1")
        measured = cases[f"n{n}-travelling-0"]["L1_over_amplitude"]
        ladder.append(dict(n=n, original=original, compact=short, candidate=measured,
                           below_both=measured < min(original, short)))
    return dict(schema="b01-cartesian-opening-v1", stage="initial", whole_C02=False,
                controls=[SUMMARY, DIGEST], cases=cases, max_field_frame=max_frame, ladder=ladder,
                adjacent_orders=[math.log2(x["candidate"]/y["candidate"]) for x, y in zip(ladder, ladder[1:])])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "originals", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = compare(args.directory, args.originals)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False, sort_keys=True)
        stream.write("\n")
