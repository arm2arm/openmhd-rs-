"""Separate the bare grid response from the motion correction on saved states."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import numpy as np
from measure import DT, Mesh, boost, check, evaluate, parse, peak, require, values
from check import PLATFORMS, read
from sample import sample, tetra_rules


def fields(mode, raw):
    mesh = Mesh(8)
    rows = iter(raw.decode("ascii").splitlines())
    output = []
    for step in range(9):
        label = "START" if not step else ("EDIT" if step % 2 else "END")
        tick = step//2
        n = 64 if not step else 65-(step-1)//2 % 2
        if label == "END":
            values(rows, "KDK", 7)
        f = parse(rows, mesh, n, label, tick)
        values(rows, "FACTORS", 512)
        values(rows, "MODEL", 4)
        active = np.array([values(rows, "FORCE", 3) for _ in range(n+64)])
        g, p = f["gas"], f["dm"]
        if label == "END":
            require(next(rows).startswith("HASH "), "checkpoint")
        shift = tick*DT*boost(mode)
        dark = p.copy()
        dark[:, 1:4] -= shift
        centered = dict(f, dm=dark)
        gas = g.copy()
        gas[:, :3] -= shift
        bare = evaluate(mesh, f, f["rows"])["a"]
        check(bare-np.concatenate((g[:, 19:22], p[:, 7:10])), "bare field")
        result = dict(active=active, bare=bare, correction=active-bare,
                      particles_only=evaluate(mesh, centered, f["rows"])["a"])
        for rule in tetra_rules():
            def force(state, cells):
                w = sample(rule, f["owner"], f["triangles"], cells, mesh.n)
                return evaluate(mesh, state, w)["a"]
            lab = force(f, g)
            aligned = force(centered, gas) if np.any(shift) else lab
            result["grid_"+str(len(rule))] = lab
            result["sampling_"+str(len(rule))] = lab-bare
            result["aligned_"+str(len(rule))] = aligned
        output.append((f["ids"], result))
    require(not list(rows), "trailing trace")
    return output


def compare(rest, moving):
    maxima = {}
    for (a, x), (b, y) in zip(rest, moving, strict=True):
        require(a == b, "paired owners")
        for name in x:
            delta = y[name]-x[name]
            changes = [peak(delta[:-64]), peak(delta[-64:])]
            maxima[name] = np.maximum(maxima.get(name, [0., 0.]), changes).tolist()
    return maxima


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 13))
    args = parser.parse_args()
    traces = read()
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {(p, law, mode):pool.submit(fields, mode, traces[law+"-"+mode+"-8", p])
                for p in PLATFORMS for law in ("balanced", "transport")
                for mode in ("mixed", "plus", "minus")}
        result = {law+"-"+m:{p:compare(jobs[p, law, "mixed"].result(),
                                        jobs[p, law, m].result()) for p in PLATFORMS}
                  for law in ("balanced", "transport") for m in ("plus", "minus")}
    for key, paths in result.items():
        for k, v in paths["slurm"].items():
            check(np.array(v)-paths["reana"][k], (key, k))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
