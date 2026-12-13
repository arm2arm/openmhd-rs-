"""Audit the REANA receipts, integrals, geometry and coupled growth controls."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import sys

import numpy as np

from frames import HERE, L, frames, require
from run_gas import CASES
from run_case import sha
from review import compare, digest, outputs, read

SMALL = ["uniform", "wave", "pilot"]
LARGE = ["adaptive", "fixed", "half"]
DM_REF = HERE.parents[2] / "tests/reference/c1_planar_collapse/877f9ecfa5/report.json"
KEEP = [0, 24, 40, 56, 72]


def build(root):
    folder = root / "gas-build"
    out, uid = outputs(folder)
    out = out / "outputs"
    meta = read(out/"build.json")
    require(meta["passed"] and digest(folder/"stage/snapshot.json") == meta["snapshot"]
            and meta["source"] == read(folder/"stage/snapshot.json")["source_revision"]
            and meta["runtime"] == digest(out/"runtime.json")
            and len(meta["commands"]) == 5 and all(
                v["status"] == 0 and v["sha"] == digest(out/f"log{i}.txt")
                for i, v in enumerate(meta["commands"])), "unverified gas build")
    require(digest(out/"gas.gz") == meta["compressed"] and sha(gzip.decompress(
        (out/"gas.gz").read_bytes())) == meta["binary_sha256"], "binary")
    return dict(parent=uid, source=meta["source"], binary=meta["binary_sha256"],
                script=digest(HERE/"run_gas.py"), ic_script=digest(HERE.parent/"planar/run_case.py"))


def growth(x, weights):
    return float(2*np.average(np.cos(2*np.pi*x/L), weights=weights))


def cic(x, masses, side=64):
    p = x*(side/L)
    ij = np.floor(p).astype(int)
    d = p-ij
    grid = np.zeros((side, side))
    for j in (0, 1):
        for i in (0, 1):
            w = ((d[:, 0] if i else 1-d[:, 0]) * (d[:, 1] if j else 1-d[:, 1]))
            np.add.at(grid, ((ij[:, 1]+j) % side, (ij[:, 0]+i) % side), w*masses)
    return grid/grid.mean()


def inspect(root, identity, name, archive):
    folder = root / ("gas-" + name)
    out, uid = outputs(folder)
    r = read(out/"run.json")
    n, profile, cap, seed = CASES[name]
    spec = r["spec"]
    require(spec == read(folder/"stage/case.json") and spec["case"] == name
            and all(spec[k] == v for k, v in identity.items()) and r["status"] == 0
            and spec["script"] == digest(folder/"stage/case.py")
            and spec["ic_script"] == digest(folder/"stage/run_case.py")
            and sha(gzip.decompress((folder/"stage/gas.gz").read_bytes())) == spec["binary"]
            and r["args"][1:] == ["--threads", str(spec["threads"]), profile, str(n), str(cap),
                                   "initial.csv", "epochs.txt"] and
            r["trace"] == digest(out/"trace.txt"), "case provenance")
    if n == 64:
        require(r["initial_sha256"] == read(DM_REF)["cases"]["fine"]["initial"], "changed ICs")
    for key, path in [("ledger", out/"steps.gz"), ("frames", out/"frames.gz")]:
        require(digest(path) == r[key]["packed"] and
                sha(gzip.decompress(path.read_bytes())) == r[key]["raw"], "corrupt output")
    with gzip.open(out/"steps.gz", "rt") as stream:
        table = list(csv.DictReader(stream))
    ledger = {k: np.array([float(row[k]) for row in table]) for k in table[0]}
    require(all(np.all(np.isfinite(v)) for v in ledger.values()) and
            np.array_equal(ledger["step"], np.arange(1, len(table)+1))
            and np.all(np.diff(ledger["a"]) > 0) and np.all(np.diff(ledger["cells"]) >= 0)
            and max(np.diff(np.log(np.r_[0.02, ledger["a"]]))) <= cap*(1+1e-9)
            and np.max(ledger["cfl"]) <= 0.85 and np.min(ledger["min_pressure"]) > 0,
            "step ledger")
    maxima = {k: float(ledger[k].max()) for k in
              ("cfl", "gcl", "remap", "mass_error", "momentum_error", "energy_error")}
    checks = {"geometry": max(maxima["gcl"], maxima["remap"]) < 1e-8,
              "budgets": all(maxima[k] < 1e-9 for k in
                             ("mass_error", "momentum_error", "energy_error"))}
    history = []
    chosen = []
    samples = KEEP if name == "adaptive" else ([72] if name in LARGE else [])
    worst_area, worst_center, density_change = 0., 0., 0.
    previous = None
    for s in frames(out/"frames.gz"):
        err, center = s.check(n)
        worst_area, worst_center = max(worst_area, err), max(worst_center, center)
        if previous is None:
            x0 = s.x.copy()
            require(s.step == 0 and len(s.x) == n*n, "initial mesh")
        else:
            m = len(previous.x)
            require(s.step > previous.step and np.array_equal(previous.born, s.born[:m])
                    and np.array_equal(previous.parent, s.parent[:m])
                    and np.all(s.born[m:] == s.epoch) and np.all(s.parent[m:] < m)
                    and len(s.x)-m <= n*n//64 and int(ledger["cells"][int(s.step)-1]) == len(s.x)
                    and ledger["a"][int(s.step)-1] == s.a, "lineage or schedule")
        previous = s
        density_change = max(density_change, float(np.max(np.abs(s.density-1))))
        history.append(dict(a=float(s.a), z=float(s.z), steps=int(s.step), cells=len(s.x),
                            peak=float(np.max(s.density)), minimum=float(s.density.min()),
                            mean_area_dense=float(np.mean(s.area[s.density > 4]))
                            if np.any(s.density > 4) else None,
                            min_width=float(np.sqrt(s.area.min())),
                            rms_offset=float(np.sqrt(np.mean(np.sum((s.centroid-s.x)**2, axis=1)/s.area)))))
        if s.epoch in samples:
            chosen.append(s.raw.tobytes())
    require(s.step == len(table) and s.a == 1, "final epoch")
    shifts = (s.x[:n*n]-x0 + L/2) % L - L/2
    rms_motion = float(np.sqrt(np.mean(np.sum(shifts**2, axis=1))))
    results = dict(workflow=uid, receipt=digest(out/"run.json"), run=r, ledger=maxima,
                   area_error=worst_area, centroid_error=worst_center,
                   min_pressure=float(ledger["min_pressure"].min()),
                   retries=int(ledger["retries"].sum()), rms_motion=rms_motion,
                   mean_advected_offset=float(ledger["free_rms"].mean()),
                   mean_lloyd_offset=float(ledger["lloyd_rms"].mean()),
                   steps=len(table), final_cells=len(s.x), checks=checks, history=history)
    if name == "uniform":
        results["uniform_density_error"] = density_change
        checks["uniform"] = density_change < 1e-8 and rms_motion < 1e-8 and len(s.x) == n*n
    elif name == "wave":
        results["wave_amplitudes"] = dict(dm=growth(s.dm[:, 0], None),
                                          gas=growth(s.centroid[:, 0], s.mass))
        checks["growth"] = all(abs(v/0.01-1) < 0.10 for v in results["wave_amplitudes"].values())
    else:
        checks["moving"] = rms_motion > 0 and results["mean_lloyd_offset"] < results["mean_advected_offset"]
        checks["insertions"] = ((len(s.x) > n*n and s.born.max() < 72 and maxima["remap"] < 1e-8)
                                if profile == "adaptive" else len(s.x) == n*n)
    if archive:
        (archive/(name+"-steps.gz")).write_bytes((out/"steps.gz").read_bytes())
        if chosen:
            sample = archive/(name+"-frames.gz")
            sample.write_bytes(gzip.compress(b"".join(chosen), compresslevel=6, mtime=0))
            results.update(sample_indices=samples, samples_sha256=digest(sample))
    return results, dict(dm=cic(s.dm[:, :2], np.ones(n*n)), gas=cic(s.centroid, s.mass))


def reduce(root, large, archive):
    identity = build(root)
    cases, grids = {}, {}
    if archive:
        archive.mkdir(parents=True, exist_ok=True)
    for name in SMALL + (LARGE if large else []):
        cases[name], grids[name] = inspect(root, identity, name, archive)
    require(len({c["workflow"] for c in cases.values()}) == len(cases), "duplicate case")
    report = dict(build=identity, cases=cases, passed=all(
        all(c["checks"].values()) for c in cases.values()))
    if large:
        report["mode_changes"] = {name: {species: compare(grids["adaptive"][species],
            grids[name][species]) for species in ("gas", "dm")} for name in ("fixed", "half")}
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--archive", type=Path)
    args = p.parse_args()
    verdict = reduce(args.root, bool(args.archive), args.archive)
    destination = args.archive/"report.json" if args.archive else args.root/"stage.json"
    destination.write_text(json.dumps(verdict, indent=2, allow_nan=False)+"\n")
    for key, record in verdict["cases"].items():
        print(key, record["steps"], record["final_cells"], record["checks"],
              record.get("wave_amplitudes", ""), record.get("uniform_density_error", ""))
    print(verdict.get("mode_changes", {}))
    if not verdict["passed"]:
        raise SystemExit(1)
