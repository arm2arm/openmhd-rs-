"""Reconstruct the first, gas-funded K08 transfer from a uniform lattice."""
from hashlib import sha256
from itertools import product
import json
from math import fsum, sqrt
from pathlib import Path

from case import digest, need
from reduce import encode, name, MODES, STEPS

SEED = .002


def lattice(side, gas_mass):
    # The origin is at the sink. Gas sites are displaced by 1/4 of a cell.
    axis = [(4*i+1)**2 for i in range(-side//2, side//2)]
    squares = sorted(map(sum, product(axis, repeat=3)))
    edge = squares[40]
    need(edge < (2*side)**2, "non-overlapping images")
    u = [sqrt(r/edge) for r in squares[:40]]
    raw = [(2-2*x)**3-4*max(0., 1-2*x)**3 for x in u]
    weights = [x/fsum(raw) for x in raw]
    mass = gas_mass/side**3
    capacity = mass/(2*max(weights))
    take = min(capacity, SEED)
    factor = fsum(x*x for x in weights)
    return dict(radius_kpc_h=1000*.252*sqrt(edge)/side, cell_mass=mass,
                sum_square=factor, maximum=max(weights), capacity=capacity,
                full_seed=take == SEED, density_ratio=1-take*factor/mass)


def compare(cases, summary):
    need(summary["passed"] and len(cases) == 16, "prior results")
    first = cases[name("direct", 8, 4)]["values"]["FIRST"][0]
    grids = {n: lattice(n, first) for n in (8, 16, 32, 64)}
    residuals = {}
    for key, case in cases.items():
        n = case["plan"]["side"]
        data = case["values"]
        low, high, _, _ = data["LIMITS"]
        need(low == high and data["TRANSFER"][0] == SEED and grids[n]["full_seed"]
             and abs(data["GAS"][0]/first-1) <= 1e-10, "uniform gas and seed")
        radius, density = data["SAMPLE"][1:3]
        residuals[key] = dict(radius=radius/grids[n]["radius_kpc_h"]-1,
                              density=density/low/grids[n]["density_ratio"]-1)
    ratio = grids[16]["density_ratio"]/grids[8]["density_ratio"]
    errors = {}
    for mode, steps in product(MODES, STEPS):
        coarse, fine = (cases[name(mode, n, steps)]["values"]["SAMPLE"] for n in (8, 16))
        errors[f"{mode}-{steps}"] = (fine[4]/coarse[4])/ratio-1
    worst = max(max(map(abs, errors.values())),
                max(abs(x) for r in residuals.values() for x in r.values()))
    return dict(grids=grids, predicted_bondi_ratio=ratio, cases=residuals,
                bondi=errors, worst=worst, passed=worst <= 1e-10)


if __name__ == "__main__":
    files = ("cases.json", "summary.json", "kernel.py", "case.py", "reduce.py")
    hashes = {k: digest(Path(k)) for k in files}
    summary = json.loads(Path("summary.json").read_bytes())
    for k in ("cases.json", "case.py", "reduce.py"):
        need(summary["inputs"][k] == hashes[k], k)
    result = compare(json.loads(Path("cases.json").read_bytes()), summary)
    result["inputs"] = hashes
    raw = encode(result)
    Path("result.json").write_bytes(raw)
    print("Verified", sha256(raw).hexdigest())
