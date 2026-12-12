"""Read-only reduction of one planar REANA campaign. Needs NumPy and SciPy."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import math
import sys

import numpy as np
from scipy.special import hyp2f1

from density import deposit
from run_case import CASES, L, OM, START, epochs

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m2/c03/recovery"))
from reduce import digest, outputs, read, require


def shell(xy):
    """Count reversed triangles. Unwrap every particle continuously first."""
    delta = np.diff(xy, axis=0)
    delta -= L * np.rint(delta/L)
    displacement = np.concatenate([xy[:1], xy[:1] + np.cumsum(delta, axis=0)])
    # Keep the initial lattice connectivity, including periodic neighbors.
    ex = np.roll(displacement, -1, axis=2) - displacement
    ey = np.roll(displacement, -1, axis=1) - displacement
    ex[:, :, -1, 0] += L
    ey[:, -1, :, 1] += L
    # The initial coordinates themselves may have crossed a box boundary.
    ex -= L * np.rint(ex[:1]/L)
    ey -= L * np.rint(ey[:1]/L)
    longest = max(float(np.max(np.abs(edge))) for edge in (ex, ey, ex-ey))
    require(longest < L/2 and np.max(np.abs(delta)) < L/4, "ambiguous lattice edge")

    def flipped(u, v):
        return np.sum(u[..., 0]*v[..., 1] - u[..., 1]*v[..., 0] < 0, axis=(1, 2))

    counts = flipped(ex, ey) + flipped(np.roll(ex, -1, axis=1), np.roll(ey, -1, axis=2))
    return counts, longest


def verify_build(root):
    folder = root / "flat-build"
    out, uid = outputs(folder)
    out = out / "outputs"
    build = read(out / "build.json")
    require(build["passed"] and build["source"] == read(folder/"stage/snapshot.json")["source_revision"]
            and build["snapshot"] == digest(folder/"stage/snapshot.json")
            and build["runtime"] == digest(out/"runtime.json")
            and len(build["commands"]) == 4 and all(
                v["status"] == 0 and v["sha"] == digest(out/f"log{i}.txt")
                for i, v in enumerate(build["commands"])), "REANA build and checks")
    packed = out / "box.gz"
    require(digest(packed) == build["compressed"] and hashlib.sha256(
        gzip.decompress(packed.read_bytes())).hexdigest() == build["binary_sha256"], "binary")
    return dict(parent=uid, source=build["source"], binary=build["binary_sha256"],
                script=digest(HERE/"run_case.py"))


def load(root, keys, case):
    n, cap = CASES[case]
    folder = root / ("flat-" + case)
    out, uid = outputs(folder)
    r = read(out / "run.json")
    require(r["spec"] == read(folder/"stage/case.json")
            and all(r["spec"][k] == v for k, v in keys.items())
            and r["spec"]["case"] == case and digest(folder/"stage/case.py") == keys["script"]
            and hashlib.sha256(gzip.decompress((folder/"stage/box.gz").read_bytes())).hexdigest()
            == keys["binary"] and r["states_sha256"] == digest(out/"states.gz"), "case provenance")
    config = dict(row.split("=") for row in r["configuration"].splitlines())
    require(config["model"] == "flat-lambda-cdm-planar-pm-v1" and config["column_axis"] == "z"
            and all(float(config[k]) == v for k, v in dict(
                box_length=L, mesh_side=n, particles=n*n, omega_m=OM, hubble_today=1,
                g=1, max_log_step=cap).items()), "force and step configuration")
    a = np.array([s["a"] for s in r["epochs"]])
    steps = np.array([s["step"] for s in r["epochs"]])
    require(np.max(np.abs(a - [START, *epochs()])) < 2e-15 and steps[0] == 0
            and np.all(np.diff(steps) == np.ceil(np.diff(np.log(a))/cap)), "epoch schedule")
    data = np.frombuffer(gzip.decompress((out/"states.gz").read_bytes()), dtype="<f8")
    data = data.reshape(len(a), n, n, 4)
    xy, q = data[..., :2], data[..., 2:]
    require(np.isfinite(data).all() and xy.min() >= 0 and xy.max() < L, "periodic finite state")
    rho = np.stack([deposit(p) for p in xy])
    folds, longest = shell(xy)
    total = r["initial"]["mass"] * n*n
    mass_error = max(abs(total / (3*OM*L**3 / (8*math.pi)) - 1),
                     float(np.max(np.abs(rho.mean(axis=(1, 2)) - 1))))
    net = np.linalg.norm(q.mean(axis=(1, 2)), axis=-1).max() / L
    record = dict(workflow=uid, receipt=digest(out/"run.json"), states=r["states_sha256"],
                  runner=r["spec"]["scriptref"], initial=r["initial_sha256"], side=n,
                  mode_hash=r["initial"]["modes_sha256"], step_cap=cap, steps=int(steps[-1]),
                  seconds=r["seconds"], mass_error=mass_error, net_q=float(net),
                  max_edge_component=longest, initial_folds=int(folds[0]),
                  final_folds=int(folds[-1]), final_peak_on_64=float(rho[-1].max()))
    return record, a, data, rho, folds


def compare(rho1, rho2):
    k = np.fft.fftfreq(64) * 64
    magnitude = np.hypot(*np.meshgrid(k, k))
    mask = (magnitude > 0) & (magnitude <= 8)
    u, v = (np.fft.fft2(rho - 1)[mask] for rho in [rho1, rho2])
    return dict(relative_l2=float(np.linalg.norm(u-v) / np.linalg.norm(v)),
                coherence=float(np.vdot(u, v).real / (np.linalg.norm(u)*np.linalg.norm(v))))


def review(root, archive):
    series = {}
    receipts = {}
    keys = verify_build(root)
    cases, final = {}, {}
    for case in CASES:
        info, a, data, rho, folds = load(root, keys, case)
        cases[case] = info
        final[case] = rho[-1]
        receipts[case] = read(root / ("flat-" + case) / "state/outputs/run.json")
        series[case + "_end"] = rho[-1]
        if case == "uniform":
            drift = float(np.abs(data[..., :2] - data[:1, ..., :2]).max() / L)
        if case == "linear":
            # Use particle positions directly and a different expression for D.
            delta = 2*np.mean(np.exp(-2j*np.pi*data[..., 0]/L), axis=(1, 2))
            d = a * hyp2f1(1/3, 1., 11/6, -(1-OM)/OM * a**3)
            theory = 0.01 * d / d[-1]
            series.update(predicted=theory, measured=delta, a=a)
            linear = dict(predicted=float(theory[-1]), measured=float(delta[-1].real),
                          relative_error=float(abs(delta[-1]/theory[-1]-1)),
                          max_relative_error=float(np.max(np.abs(delta/theory-1))))
        if case == "fine":
            series.update(xy=data[..., :2], initial=data[0], endpoint=data[-1])
            history = [dict(a=float(ai), z=float(1/ai-1), peak=float(r.max()),
                            rms=float(r.std()), folds=int(f)) for ai, r, f in zip(a, rho, folds)]
    require(len({v["workflow"] for v in cases.values()}) == len(CASES)
            and len({cases[c]["initial"] for c in ("coarse", "medium", "fine")}) == 1
            and len({cases[c]["mode_hash"] for c in ("coarse", "medium", "fine", "spatial")}) == 1,
            "independent cases and matched inputs")
    pairs = {l+"_"+r: compare(final[l], final[r]) for l, r in (
        ("coarse", "medium"), ("medium", "fine"), ("fine", "spatial"))}
    dt = pairs["medium_fine"]["relative_l2"]
    checks = dict(mass=all(c["mass_error"] <= 1e-12 for c in cases.values()),
                  momentum=all(c["net_q"] <= 1e-12 for c in cases.values()),
                  uniform=drift < 1e-11, linear=linear["relative_error"] < 0.02,
                  folding=history[0]["folds"] == 0 and history[-1]["folds"] > 0,
                  concentration=history[-1]["peak"] > 5,
                  dt=dt < 0.01 and dt < pairs["coarse_medium"]["relative_l2"])
    archive.mkdir(exist_ok=True, parents=True)
    artifact = archive/"samples.npz"
    np.savez_compressed(artifact, **series)
    manifests = archive/"receipts.json.gz"
    manifests.write_bytes(gzip.compress(json.dumps(receipts, indent=2).encode(), mtime=0))
    return dict(build=keys, cases=cases, samples_sha256=digest(artifact),
                receipts_sha256=digest(manifests), uniform_drift=drift, linear=linear, comparisons=pairs,
                checks=checks, passed=all(checks.values()), fine=history)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    result = review(args.root, args.archive)
    (args.archive / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("cases", "fine")}, indent=2))
    print(result["fine"][0], result["fine"][-1])
