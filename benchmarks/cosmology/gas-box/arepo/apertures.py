"""Audit the unrefined snapshots with fixed apertures. See ../shock/planes/PROTOCOL.md."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from compare import BOLTZMANN, IONIZED, WIDTH, arepo, halo, read


def offset(delta):
    return (delta + WIDTH / 2) % WIDTH - WIDTH / 2


def gas_budget(state, center, radius, core):
    gas, dark = state["gas"], state["dark"]
    mass = gas["mass"]
    heat = gas["energy"] - 0.5 * (gas["momentum"]**2).sum(1) / mass
    temp = heat / mass / state["a"]**2 / (1.5 * BOLTZMANN / IONIZED)
    dense = mass / gas["volume"] >= 1000 * mass.sum() / WIDTH**3

    def distance(species):
        return np.sqrt((offset(species["place"] - center)**2).sum(1))

    r = distance(gas)
    inner = r < radius  # temperature and fraction in judge.halo
    # Native M200 includes the outermost particle or cell. Keep it separate.
    dm = dark["mass"][distance(dark) <= radius].sum()
    mg = mass[r <= radius].sum()

    def sample(mask, total):
        m = mass[mask].sum()
        return dict(cells=int(mask.sum()), gas=float(m), fraction=float(m / total),
                    mean_cell=float(mass[mask].mean() / mass.mean()) if m else None,
                    kelvin=float(np.average(temp[mask], weights=mass[mask])) if m else None)

    def partition(mask):
        total = mass[mask].sum()
        return dict(all=sample(mask, total), dense=sample(mask & dense, total),
                    other=sample(mask & ~dense, total))

    return dict(radius=radius, dark=float(dm), gas=float(mg), mass=float(dm + mg),
                box=partition(np.ones(len(mass), dtype=bool)), halo=partition(inner),
                radial=dict(core=sample(r < core, mass[inner].sum()),
                            outer=sample(inner & (r >= core), mass[inner].sum())))


def difference(ours, theirs):
    """Symmetric product decomposition in K. Leave empty-bin contrasts unidentified."""
    result = {}
    for key in ("box", "halo", "radial"):
        weight, within, unmatched = 0., 0., 0.
        for name in ours[key].keys() - {"all"}:
            a, b = ours[key][name], theirs[key][name]
            u, v = a["fraction"], b["fraction"]
            x, y = a["kelvin"], b["kelvin"]
            if x is None or y is None:
                unmatched += v * (y or 0.) - u * (x or 0.)
            else:
                weight += (v - u) * (y + x) / 2
                within += (v + u) * (y - x) / 2
        whole = "halo" if key == "radial" else key
        total = theirs[whole]["all"]["kelvin"] - ours[whole]["all"]["kelvin"]
        np.testing.assert_allclose(weight + within + unmatched, total, atol=1e-6)
        result[key] = dict(weight=weight, within=within, unmatched=unmatched, delta=total)
    return result


def compare(ours, theirs, replay):
    states = dict(ours=read(ours), arepo=arepo(theirs))
    native = {k: halo(v) for k, v in states.items()}
    side = round(len(states["ours"]["dark"]["mass"]) ** (1 / 3))
    base = Path(__file__).parent / "rows" / f"arepo-{side}.json"
    archived, measured = (json.loads(p.read_bytes()) for p in (base, replay))
    if side not in (32, 64) or measured["checks"] != archived["checks"]:
        raise ValueError("unmatched original verdicts or values")
    centers = {k: np.array(h["center"]) for k, h in native.items()}
    delta = offset(centers["arepo"] - centers["ours"])
    middle = centers["ours"] + delta / 2
    radius = min(h["r200_comoving"] for h in native.values())
    samples = {}
    for aperture in ("native", "matched", "midpoint"):
        rows = {}
        for k, state in states.items():
            n = native[k]
            if abs(state["a"] - 1) > 1e-6 or n != archived[k]["halo"] or n != measured[k]["halo"]:
                raise ValueError("native halo mismatch")
            row = gas_budget(state, middle if aperture == "midpoint" else centers[k],
                             n["r200_comoving"] if aperture == "native" else radius, radius / 4)
            if aperture == "native":
                np.testing.assert_allclose(row["mass"], n["m200"], rtol=1e-11)
                np.testing.assert_allclose(row["halo"]["all"]["kelvin"], n["kelvin"], rtol=1e-11)
            rows[k] = row
        samples[aperture] = dict(**rows, temperature_difference=difference(*rows.values()))
    return dict(side=side, checks=measured["checks"], center_gap=float(np.linalg.norm(delta)),
                sha256={k: hashlib.sha256(p.read_bytes()).hexdigest()
                        for k, p in zip(("ours", "arepo", "archive"), (ours, theirs, base))},
                apertures=samples)


if __name__ == "__main__":
    print(json.dumps(compare(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
