"""Audit plane-work stdout files LAW-N-RATE.txt against the frozen mass bins."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import profile as p

REFERENCE = HERE.parent / "rows/reference-4096.json"
WANTED = json.loads(REFERENCE.read_bytes())
FIELDS = ("steps trials net impulse mechanical chain entropy_loss pressure_min width_min "
          "kinetic change expansion effective momentum open").split()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def affine_kinetic(v):
    """Two-point Gauss integration of v²/2 on each equal gas mass interval."""
    r = np.roll(v, -1)
    center, offset = 0.5*(v+r), (v-r)/(2*np.sqrt(3))
    return p.PART * np.mean((center+offset)**2 + (center-offset)**2) / 4


def measure(layers, n, budget, affine=False):
    index, x, v, heat, dark, dv, h = layers.T
    require(np.array_equal(index, np.arange(n)), "layer labels")
    require(np.isfinite(layers).all() and (heat > 0).all() and (h > 0).all(), "gas state")
    np.testing.assert_allclose(h, np.diff(np.append(x, x[0] + 1)), atol=1e-14)
    momentum = np.mean(p.PART*v + (1-p.PART)*dv)
    kinetic = np.mean(p.PART*v**2 + (1-p.PART)*dv**2) / 2
    if affine:
        kinetic = affine_kinetic(v) + (1-p.PART)*np.mean(dv**2)/2
    require(abs(momentum) <= 1e-10 and abs(kinetic - budget["kinetic"]) <= 1e-14, "totals")
    mass = np.full(n, p.PART / n)
    mid = x + h/2
    speed = (v + np.roll(v, -1))/2
    ratio = heat / (mass * p.COLD * (n*h)**(1-p.GAMMA))
    require(ratio.min() >= 1-1e-10, "local entropy")
    q = (np.arange(n) + 0.5) / n - 0.5
    sides = []
    for sign in (-1, 1):
        ids = np.where(sign * mid > 0)[0][::sign]
        require(len(ids) == n//2, "split")
        m = mass[ids]
        row = p.half(sign*mid[ids], m, h[ids], -sign*speed[ids]*m, heat[ids],
                     m*np.log10(ratio[ids]))
        row["fold"] = p.fold(sign*q[ids], sign*dark[ids])
        sides.append(row)
    result = {k: (sides[0][k] + sides[1][k])/2 for k in sides[0]}
    result["total"] = heat.sum()
    return result


def audit(file, law, n, rate, manifest):
    raw = file.read_bytes()
    job = json.loads(manifest.read_bytes())["runs"][file.stem]
    require(sha256(raw).hexdigest() == job["output_sha256"], "changed output " + file.stem)
    lines = iter(raw.decode().splitlines())
    require(next(lines) == f"PLANE_V1 {law} {n} {rate}", "identity")
    profiles, failures, budgets, before = {}, [], {}, {}
    for epoch in p.EPOCHS:
        label = f"{epoch:.2f}"
        tag, a, *data = next(lines).split()
        require(tag == "A" and float(a) == epoch and len(data) == len(FIELDS), "epoch")
        b = dict(zip(FIELDS, map(float, data)))
        require(np.isfinite(list(b.values())).all() and 1 <= b["trials"] <= 32
                and min(b["pressure_min"], b["width_min"]) > 0
                and max(b[k] for k in ("net", "entropy_loss")) <= 1e-10
                and max(b[k] for k in ("chain", "mechanical", "impulse")) <= 1e-11, "budget")
        budgets[label] = b
        layers = [next(lines).split() for _ in range(n)]
        require(all(r[0] == "L" and len(r) == 8 for r in layers), "layer record")
        row = measure(np.array([r[1:] for r in layers], dtype=float), n, b, law == "affine")
        row["errors"] = p.errors(row, WANTED[label])
        profiles[label] = {**p.plain(row), "errors": row["errors"], "total": row["total"],
                           "front_mass": row["front_mass"]}
        if epoch in p.BEFORE:
            delta = row["total"] - p.compressed(epoch)
            value = delta / (p.compressed(epoch) if epoch < 0.95 else WANTED["1.10"]["total"])
            before[label] = value
            if n >= 64 and abs(value) > (0.10 if epoch < 0.95 else 0.01):
                failures.append(label+" compression")
            if n >= 64 and row["too_cold"] > 0.01:
                failures.append(label+" too cold")
        if n >= 64 and epoch in p.AFTER:
            for name, pair in p.LIMITS.items():
                bound = pair[int(n == 128)]
                if name == "front_mass":
                    bound = min(bound, 0.031 if n == 64 else 0.016)
                if abs(row["errors"][name]) > bound:
                    failures.append(label+" "+name)
        if b["momentum"] > 1e-6:
            failures.append(label+" momentum")
    require(next(lines, None) is None, "trailing record")
    if n >= 64 and not 0.85 <= row["jump"] <= 1.10:
        failures.append("1.50 jump")
    if abs(b["open"]) > 0.02:
        failures.append("1.50 energy")
    return dict(sha256=sha256(raw).hexdigest(), failures=failures, before=before,
                profiles=profiles, budgets=budgets)


def compare(folder, law, manifest=HERE / "provenance.json"):
    sizes = [(32, 1), (64, 1), (64, 2)]
    if law not in ("curvature", "compact", "affine"):
        sizes.append((128, 1))
    cases = {f"{n}-{rate}": audit(folder/f"{law}-{n}-{rate}.txt", law, n, rate, manifest)
             for n, rate in sizes}
    failures, clock = [], {}
    for epoch in p.AFTER:
        a = f"{epoch:.2f}"
        grid = [cases[f"{n}-1"]["profiles"][a] for n, rate in sizes if rate == 1]
        med, fine = grid[1], cases["64-2"]["profiles"][a]
        for k in p.PROFILES:
            if any(lo["errors"][k] <= hi["errors"][k] for lo, hi in zip(grid, grid[1:])):
                failures.append(a+" "+k+" refinement")
        clock[a] = dict(total=abs(fine["total"]/med["total"]-1),
                        mass=abs(fine["front_mass"]-med["front_mass"]))
        if clock[a]["total"] > 0.03 or clock[a]["mass"] > 0.016:
            failures.append(a+" clock")
    return dict(cases=cases, between_failures=failures, clock=clock)


if __name__ == "__main__":
    laws = ("curvature",) if sys.argv[2:] == ["curvature"] else ("local", "strain")
    result = {k: compare(Path(sys.argv[1]), k) for k in laws}
    result["reference_sha256"] = sha256(REFERENCE.read_bytes()).hexdigest()
    print(json.dumps(result, indent=1, allow_nan=False))
