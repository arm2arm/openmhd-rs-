"""Audit REANA states and compare cold runs with two coarse observations."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from restrict import HERE, check, describe, p, project

BASE = HERE.parent
WANTED = json.loads((BASE.parent/"rows/reference-4096.json").read_bytes())


def restricted(source, n, key, ref):
    raw = HERE/"states"/f"gas-{source}-{key}.npz"
    digest = sha256(raw.read_bytes()).hexdigest()
    check(digest == json.loads((HERE/"provenance.json").read_bytes())["states"][raw.name], "digest")
    with np.load(raw, allow_pickle=False) as data:
        check(float(data["a"]) == float(key) and data["m"].size == source, "identity")
        x, m, v, energy = [data[k] for k in ("x", "m", "v", "energy")]
    w = np.diff(x)
    heat = m*(energy-v**2/2)
    entropy = m*np.log10(heat/(m*p.COLD*(m/(p.PART*w))**(p.GAMMA-1)))
    native, fine = describe((x, m, heat, entropy), v, ref, local=False)
    stored = json.loads((BASE.parent/f"rows/reference-{source}.json").read_bytes())[key]
    for k in (*p.PROFILES, "front_mass", "front_place", "jump"):
        check(p.plain(fine[0][k]) == stored[k], "native "+k)
    values, cell, dual, edges, budget = project(x, m, v, energy, n)
    result = dict(budget=budget, native=native)
    for name, velocity in (("cell", cell), ("dual", dual)):
        summary, rows = describe(values, velocity, ref)
        largest = {k: max(float(np.max(abs(a[k]-b[k]))) for a, b in zip(rows, fine))
                   for k in p.PROFILES}
        check(all(largest[k] < 1e-8 for k in p.PROFILES if k != "speed" or name == "cell"),
              "bins changed")
        summary["max_bin_change"] = largest
        summary["speed_change"] = [(a["speed"] - b["speed"]).tolist() for a, b in zip(rows, fine)]
        both = {k: (rows[0][k]+rows[1][k])/2 for k in rows[0]}
        # The gas projection does not sample the dark sheets. Only retain gas errors.
        both.update(total=heat.sum(), fold=stored["fold"])
        gas = p.errors(both, ref)
        del gas["fold"]
        summary["gas_errors"] = gas
        result[name] = summary
    return result


def trajectories(file, n, info, variation=False):
    raw = gzip.decompress(file.read_bytes())
    check(sha256(raw).hexdigest() == info["sha256"], "cold SHA")
    lines = iter(raw.decode().splitlines()[1:])
    for epoch in p.EPOCHS:
        check(float(next(lines).split()[1]) == epoch, "cold epoch")
        points = np.array([next(lines).split()[1:] for _ in range(n)], dtype=float)
        if epoch not in p.AFTER:
            continue
        key = f"{epoch:.2f}"
        _, x, v, heat, _, _, h = np.roll(points, -n//2, axis=0).T
        x[n//2:] += 1
        edges = np.append(x, x[0]+1)
        check(np.max(abs(np.diff(edges)-h)) < 1e-14, "periodic width")
        m = np.full(n, p.PART/n)
        entropy = m*np.log10(heat/(m*p.COLD*(n*h)**(1-p.GAMMA)))
        summary, _ = describe((edges, m, heat, entropy), (v+np.roll(v, -1))/2, WANTED[key])
        errors = info["profiles"][key]["errors"]
        check(abs(abs(summary["mean"]["signed"])-errors["front_place"]) <= 1e-10
              and abs(abs(summary["mean"]["mass_offset"])-errors["front_mass"]) <= 1e-10,
              "changed cold front")
        if variation:
            inward = -(v + np.roll(v, -1)) / 2
            mask = (np.arange(n//2) + 0.5) * 2/n < WANTED[key]["front_mass"]
            summary["velocity_variation"] = np.mean([
                np.abs(np.diff(u[mask])).sum() / np.max(u)
                for u in (inward[:n//2], -inward[n//2:][::-1])])
        yield key, summary


def compare(samples, files):
    result = {}
    for study in files:
        for law, series in json.loads(study.read_bytes()).items():
            if law == "reference_sha256":
                continue
            for case, info in series["cases"].items():
                n = int(case.split("-")[0])
                name = f"{law}-{case}"
                results = {}
                for key, summary in trajectories(study.parent/"layers"/(name+".txt.gz"), n, info):
                    baseline = samples["4096"][str(n)][key]["dual"]
                    summary["minus_dual"] = {k: x - baseline["mean"][k]
                                             for k, x in summary["mean"].items()}
                    results[key] = summary
                result[name] = results
    return result


if __name__ == "__main__":
    samples = {str(s): {str(n): {a: restricted(s, n, a, WANTED[a])
                                 for a in ("1.20", "1.35", "1.50")}
                       for n in (32, 64, 128)} for s in (2048, 4096)}
    output = dict(samples=samples, evolved=compare(samples, [BASE/"cold.json", BASE/"curvature.json"]))
    print(json.dumps(output, allow_nan=False, indent=1))
