"""Reconstruct the work identity on adaptive and changing-contact paths."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import numpy as np
from run import sha
from measure_grid import DT, HERE, Mesh, check, read_frame, require, values
from budget import partition, source
from check_grid import DATA, PLATFORMS, read
from contact import contact, records
from sample import cic

CONTACT = DATA.parents[1]/"m4_volume_cic"/"4fe11a1392"


def endpoint(mesh, f, b, e, diag, half):
    s = source(mesh, f, np.zeros(3), b, e, diag)
    n = mesh.n
    phi = np.fft.fftn(s["phi"].reshape((n,)*3))
    force = np.fft.ifftn(mesh.gradient*phi, axes=(1, 2, 3)).real.reshape(3, -1).T
    g, p = f["gas"], f["dm"]
    w, d = s["w"], cic(n, p[:, 1:4])
    gas, dark = w @ force, d @ force
    if "active" in f:
        check(np.concatenate((gas, dark))-f["active"]["a"], "applied acceleration")
    check(g[:, 8] @ gas+p[:, 0] @ dark, "net impulse")
    # Use the velocity at the midpoint of this half kick. Closing
    # momentum is recorded after its kick, so the increment is negative.
    pg = g[:, 9:12]+0.5*half*g[:, 8:9]*gas
    pd = p[:, 0:1]*(p[:, 4:7]+0.5*half*dark)
    s["current"] = np.stack((pg.T @ w, pd.T @ d))
    s["nodes"] = np.stack((g[:, 8] @ w, s["dark"]))
    s["force"] = force.T
    s["kinetic"] = 0.5*p[:, 0] @ np.sum(p[:, 4:7]**2, axis=1)
    s["gas_total"] = g[:, 12].sum()
    return s


def identity(mesh, a, b, h):
    n = mesh.n
    old, new = a["current"], b["current"]
    first, last = a["force"], b["force"]
    work = (h/2)*np.sum(old*first+new*last, axis=(1, 2))
    check(work-[b["gas_total"]-a["gas_total"], b["kinetic"]-a["kinetic"]],
          "work of endpoint momenta")
    pieces = partition(a, b, work)
    avg = 0.5*(a["phi"]+b["phi"])
    current = 0.5*(old+new)
    f = np.fft.fftn(current.reshape(2, 3, n, n, n), axes=(2, 3, 4))
    div = np.fft.ifftn((-mesh.gradient*f).sum(axis=1), axes=(1, 2, 3)).real.reshape(2, -1)
    defect = (b["nodes"]-a["nodes"])+h*div
    check(defect.sum(axis=1), "mean continuity residual")
    weighted = defect @ avg
    temporal = (h/4)*np.sum((new-old)*(last-first), axis=(1, 2))
    expected = [pieces["gas_residual"], pieces["particle_residual"]+pieces["diagonal"]]
    err = check(weighted+temporal-expected, "species continuity identity")
    # Count conjugate modes in the full transform, with a single weight
    # for a mode on an intersection of Nyquist planes.
    cross = (np.fft.fftn(defect.reshape(2, n, n, n), axes=(1, 2, 3))
             * np.fft.fftn(avg.reshape((n,)*3)).conj()).real/n**3
    mask = np.any(np.indices((n,)*3) == n//2, axis=0)
    edge, interior = [cross[:, v].sum(axis=1) for v in (mask, ~mask)]
    check(edge+interior-weighted, "Fourier sum")
    for field, term in (("continuity", weighted), ("nyquist", edge),
                        ("interior", interior), ("covariance", temporal)):
        pieces["gas_"+field] = float(term[0])
        pieces["particle_"+field] = float(term[1])
    return dict(terms=pieces, error=err)


def measure(key, raw):
    runs = []
    if key.startswith("contact"):
        mesh, h = Mesh(8), contact.H
        frames, original = records(raw, mesh)
        controls = []
        for f, label in zip(frames, ("START", "CONTACT", "END"), strict=True):
            e, diag = f["energy"]
            if key == "contact-centroid":
                f = dict(f, rows=cic(mesh.n, f["gas"][:, :3]+f["gas"][:, 3:6]))
                e = original[label][0][13]
            else:
                f["active"] = {"a":np.r_[f["gas"][:, 19:22], f["dm"][:, 7:10]]}
            controls.append((f, np.ones(mesh.n**3), e, diag))
        runs = list(zip(controls[:-1], controls[1:], strict=True))
        edits = 0.
    else:
        mesh, h = Mesh(int(key.split("-")[-1])), DT
        rows = iter(raw.decode("ascii").splitlines())
        values(rows, "GRID", 10)
        before = read_frame(mesh, rows, "START", 0, 64)
        origin = endpoint(mesh, *before, 0.)
        edits = 0.
        for i in range(4):
            count = 64 if key == "grid-fixed-8" else 65-i % 2
            check(values(rows, "GRID", 10)[1:], "rest frame")
            start = read_frame(mesh, rows, "EDIT", i, count)
            edits += float(start[2]-before[2])
            values(rows, "KDK", 7)
            check(values(rows, "GRID", 10)[1:], "rest frame")
            end = read_frame(mesh, rows, "END", i+1, count)
            require(next(rows).startswith("HASH "), "missing checkpoint")
            runs.append((start, end))
            before = end
        require(not list(rows), "trailing grid trace")
    windows = []
    for i, (start, end) in enumerate(runs):
        a = endpoint(mesh, *start, h/2)
        b = endpoint(mesh, *end, -h/2)
        windows.append(identity(mesh, a, b, h))
        if not i:
            initial = a if key.startswith('contact') else origin
    sums = {field:sum(x["terms"][field] for x in windows) for field in windows[0]["terms"]}
    change = sum(b[k]-initial[k] for k in ("gas_total", "kinetic", "energy"))
    change -= b["diagonal"]-initial["diagonal"]
    check(change-edits-sums["gas_residual"]-sums["particle_residual"], "whole path")
    return dict(windows=windows, totals=sums, change=float(change), edits=edits)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 13))
    args = parser.parse_args()
    traces = {k:v for k, v in read().items() if k[0].startswith(("grid-mixed", "grid-fixed"))}
    index = json.loads((CONTACT/"index.json").read_bytes())
    data = (CONTACT/"traces.json.gz").read_bytes()
    require(index["source"].startswith(CONTACT.name) and index["sha256"] == sha(data),
            "contact release or archive")
    for k in ("contact.py", "../../topology-clocks/verify_gravity.py"):
        require(sha((HERE.parent/k).read_bytes()) == index["scripts"][k], k)
    archive = json.loads(gzip.decompress(data))
    for law in ("centroid", "volume"):
        for system in PLATFORMS:
            raw = archive[system][law].encode("ascii")
            receipt = index["cases"][law][system]
            require(receipt["trace"] == sha(raw) and receipt["status"] == 0, "contact trace")
            traces["contact-"+law, system] = raw
    require(len(traces) == 12, "missing controls")
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {k:pool.submit(measure, k[0], raw) for k, raw in traces.items()}
        results = {key:{p:jobs[key,p].result() for p in PLATFORMS}
                   for key in sorted({k for k, _ in jobs})}
    for key, paths in results.items():
        a, b = [paths[p] for p in PLATFORMS]
        check([a["change"]-b["change"], a["edits"]-b["edits"]], "platform changes")
        for u, v in zip(a["windows"], b["windows"], strict=True):
            check([x-v["terms"][k] for k, x in u["terms"].items()], (key, "platform"))
    print(json.dumps(results, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
