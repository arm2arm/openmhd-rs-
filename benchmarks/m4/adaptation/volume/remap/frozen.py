"""Reference on saved volume-force states. No active forces or hydro updates here."""
from concurrent.futures import ProcessPoolExecutor
import argparse
import gzip
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sample import Mesh, require, peak, cic
from review import parse
from verify_archive import REFERENCE, PLATFORMS, read_archive, close

KEYS = ("mixed-4", "mixed-8", "mixed-16", "off-8", "fixed-8")
RETAINED = REFERENCE.parents[1]/"m4_adaptation/779654b2bd"


def check(err, label, tol=1e-10):
    maximum = peak(err)
    require(maximum <= tol, (label, maximum))
    return maximum


def centroids(f):
    g = f["gas"]
    return g[:, :3]+g[:, 3:6]


class Sites:
    """Transport a dense set of mass shares in persistent owner order."""
    def __init__(self, initial):
        self.x = centroids(initial)
        self.w = np.eye(64)

    def transfer(self, prev, cur):
        a, b = prev["ids"], cur["ids"]
        if a == b:
            return
        old, new = prev["gas"][:, 8], cur["gas"][:, 8]
        change, = set(a)^set(b)
        common = sorted(set(a) & set(b))
        src, dst = ([ids.index(i) for i in common] for ids in (a, b))
        parts = np.zeros((len(b), 64))
        if change in b:
            parts[dst] = self.w[src]
            moved = old[src]-new[dst]
            require(moved.min() >= -1e-14, "split reversed")
            parts[b.index(change)] = np.maximum(0., moved) @ self.w[src]/new[b.index(change)]
        else:
            moved = new[dst]-old[src]
            require(moved.min() >= -1e-14, "merge reversed")
            parts[dst] = (old[src, None]*self.w[src]
                          + np.maximum(0., moved[:, None])*self.w[a.index(change)])/new[dst, None]
        check(parts.sum(axis=1)-1, "retained partition", 1e-12)
        check(old @ self.w-new @ parts, "site mass", 1e-13)
        self.w = parts

    def drift(self, prev, cur):
        require(prev["ids"] == cur["ids"], "changed owner during drift")
        dx = centroids(cur)-centroids(prev)
        dx -= np.round(dx)
        require(peak(dx) < 0.1, "ambiguous chart")
        shares = prev["gas"][:, 8:9]*self.w
        self.x += shares.T @ dx/shares.sum(axis=0)[:, None]

    def rows(self, n):
        return self.w @ cic(n, self.x)


def normalized(v, b):
    q = v*b
    return q/q.sum(axis=1)[:, None]


def fit(v, m, b, target):
    require(np.all(target > 0), "uncovered PM node")
    # Dense reference uses matrix-vector products. The Rust update is sparse.
    for i in range(2049):
        col = b*((m/(v @ b)) @ v)
        require(np.all(col > 0), "unsupported target")
        residual = peak(col/target-1.)
        if residual <= 1e-12:
            return b, i, residual
        b = b*(target/col)
        b /= np.max(b)
    raise ValueError(("unconverged node masses", residual))


def evaluate(mesh, f, gas):
    g, p = f["gas"], f["dm"]
    check(gas.sum(axis=1)-1, "partition", 1e-11)
    require(np.min(gas) >= 0, "negative gas weight")
    m = np.r_[g[:, 8], p[:, 0]]
    dm = cic(mesh.n, p[:, 1:4])
    a, phi = mesh.solve(np.concatenate((gas, dm)), m)
    check(m @ a, "net force")
    e = 0.5*(m @ phi)
    diag = 0.5*(p[:, 0] @ mesh.particle_self(dm, p[:, 0]))
    return dict(a=a, grid=g[:, 8] @ gas, energy=float(e), diagonal=float(diag))


def force_errors(f, a):
    g, p = f["gas"], f["dm"]
    error = a-np.concatenate((g[:, 19:22], p[:, 7:10]))
    return [float(np.sqrt(np.mean(np.sum(r*r, axis=1))))
            for r in (error[:len(g)], error[len(g):])]


def edit_errors(old, new):
    return [check(new["grid"]-old["grid"], "edit grid"),
            check(new["energy"]-old["energy"], "edit potential"),
            check(new["a"][-64:]-old["a"][-64:], "edit acceleration")]


def frozen(key, raw):
    mode, side = key.split("-")
    mesh = Mesh(int(side))
    rows = iter(raw.decode().splitlines())
    factors = np.ones(mesh.n**3)
    records = []
    prev = None
    if mode == "off":
        prior = [np.array(l.split()[1:], float) for l in
                 gzip.decompress((RETAINED/"off.gz").read_bytes()).decode().splitlines()
                 if l.startswith(("START ", "EDIT ", "END "))]
        require(len(prior) == 9, "retained trace")
    for step in range(9):
        tick = step//2
        label = "START" if step == 0 else "EDIT" if step % 2 else "END"
        n = 64 if not step or mode == "fixed" else 65-((step-1)//2)%2
        if label == "END":
            require(next(rows).startswith("KDK "), "kick")
        f = parse(rows, mesh, n, label, tick)
        if label == "END":
            require(next(rows).startswith("HASH "), "checkpoint")
        iterations, residual = 0, 0.
        if not step:
            sites = Sites(f)
        elif label == "EDIT":
            sites.transfer(prev, f)
            factors, iterations, residual = fit(f["rows"], f["gas"][:, 8], factors, weight["grid"])
        else:
            sites.drift(prev, f)
        v = f["rows"]
        unmodified = evaluate(mesh, f, v)
        check(force_errors(f, unmodified["a"]), "archived force")
        check(f["energy"]-[unmodified["energy"], unmodified["diagonal"]], "archived potential")
        old_site, old_weight = (site, weight) if step else (None, None)
        site = evaluate(mesh, f, sites.rows(mesh.n))
        weight = evaluate(mesh, f, normalized(v, factors))
        report = dict(label=label, iteration=iterations, residual=residual,
                      factor_ratio=float(factors.max()/factors.min()),
                      grid_l1=float(np.abs(weight["grid"]-unmodified["grid"]).sum()),
                      site=force_errors(f, site["a"]), weight=force_errors(f, weight["a"]))
        if mode == "fixed":
            check(report["weight"], "unnecessary change to fixed mesh")
        if mode == "off":
            sm = f["gas"][:, 8] @ sites.w
            gas_diag = 0.5*sm @ mesh.particle_self(cic(mesh.n, sites.x), sm)
            report["retained_error"] = check(prior[step][13:15]-[site["energy"],
                    site["energy"]-site["diagonal"]-gas_diag], "retained off PM")
        if label == "EDIT":
            report["site_edit"] = edit_errors(old_site, site)
            report["weight_edit"] = edit_errors(old_weight, weight)
        records.append(report)
        prev = f
    require(not list(rows), "trailing data")
    return dict(frames=records, rms={name:np.sqrt(np.mean(np.square(
        [r[name] for r in records]), axis=0)).tolist() for name in ("site", "weight")})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 11))
    args = parser.parse_args()
    traces = read_archive(REFERENCE)
    with ProcessPoolExecutor(args.workers) as pool:
        futures = {(k, p):pool.submit(frozen, k, traces[k, p][0]) for k in KEYS for p in PLATFORMS}
        results = {k:{p:futures[k, p].result() for p in PLATFORMS} for k in KEYS}
    for k in KEYS:
        a, b = (results[k][p] for p in PLATFORMS)
        require(close(a, b), ("platform mismatch", k))
    print(json.dumps(results, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
