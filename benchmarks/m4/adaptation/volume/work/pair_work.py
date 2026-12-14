"""Separate pair reciprocity and gas work on the archived contact trajectories."""
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from pathlib import Path

import numpy as np

from replay import (CONTACT, PLATFORMS, Mesh, check, cic, compare, contact, endpoint,
                    gas, identity, particle, records, require, sha)
from sample import peak

HERE = Path(__file__).resolve().parent


def integrated_rows(n, x, dx):
    """Mean derivative of the CIC weights on a straight, single-voxel drift."""
    lo = np.floor(n*x).astype(int)
    require(np.array_equal(lo, np.floor(n*(x+dx))), "grid crossing requires piecewise integration")
    grad = np.zeros((len(x), 3, n**3))
    for sign in (-1, 1):
        frac = n*(x + (0.5+sign/np.sqrt(12))*dx)-lo
        for bits in product(range(2), repeat=3):
            i, j, k = ((lo+bits) % n).T
            node = i+n*(j+n*k)
            weights = np.where(bits, frac, 1-frac)
            for axis in range(3):
                other = weights[:, (axis+1) % 3]*weights[:, (axis+2) % 3]
                grad[np.arange(len(x)), axis, node] += 0.5*n*(2*bits[axis]-1)*other
    check(grad.sum(axis=2), "constant field")
    change = cic(n, x+dx)-cic(n, x)
    check(np.einsum("ia,ian->in", dx, grad)-change, "CIC weight derivative")
    return grad


def fields(mesh, rows):
    """One periodic potential and acceleration field per source."""
    n = mesh.n
    axes = (-3, -2, -1)
    freq = np.fft.fftn(rows.reshape(-1, n, n, n), axes=axes)*mesh.kernel
    phi = np.fft.ifftn(freq, axes=axes).real.reshape(len(rows), -1)*n**3
    g = np.fft.ifftn(freq[:, None]*mesh.gradient, axes=axes).real.reshape(len(rows), 3, -1)*n**3
    return phi, g


def path_forces(mesh, x, dx, mass, gas_nodes):
    n = mesh.n
    grad = integrated_rows(n, x, dx)
    samples = []
    for pos, nodes in zip((x, x+dx), gas_nodes, strict=True):
        w = mass[:, None]*cic(n, pos)
        # Each particle is a separate source. The last row is all gas.
        phi, g = fields(mesh, np.vstack((w, nodes)))
        force = np.einsum("in,jan->ija", w, g)
        pair_energy = w @ phi[:-1].T
        samples.append((w, phi, force, pair_energy))
    w0, phi0, f0, e0 = samples[0]
    w1, phi1, f1, e1 = samples[1]
    avg = 0.5*(phi0+phi1)
    spectral = 0.5*(f0+f1)
    directed = -mass[:, None, None]*np.einsum("ian,jn->ija", grad, avg)
    change = (w1-w0) @ avg.T
    check(change+np.einsum("ia,ija->ij", dx, directed), "each directed path work")
    check(e1-e0-change[:, :-1]-change[:, :-1].T, "symmetric pair product rule")
    i = np.arange(len(mass))
    check(spectral[i, i], "self force")
    directed[i, i] = 0.
    spectral[i, i] = 0.
    change[i, i] = 0.
    f = spectral[:, :-1]
    g = directed[:, :-1]
    reciprocal = (g-g.swapaxes(0, 1))/2
    check(f+f.swapaxes(0, 1), "spectral action and reaction")
    check(reciprocal+reciprocal.swapaxes(0, 1), "reciprocal action and reaction")
    check((reciprocal-f).sum(axis=(0, 1)), "unchanged total pair force")
    diff = np.einsum("ia,ija->ij", dx, reciprocal-g)
    phase = -0.5*np.sum((dx[:, None]+dx[None, :])*(g+g.swapaxes(0, 1)), axis=2)
    error = check(diff+diff.T-phase, "common displacement work")
    check(diff.sum()-np.triu(phase, 1).sum(), "unordered pair count")
    return spectral, directed, reciprocal, change.sum(axis=1), error


def manufactured():
    mesh = Mesh(8)
    x = np.array([[0.16, 0.17, 0.21], [0.30, 0.19, 0.22]])
    dx = np.tile([0.014, -0.013, 0.007], (2, 1))
    mass = np.array([0.125, 0.25])
    zeros = np.zeros((2, 8**3))
    _, g, pair, change, _ = path_forces(mesh, x, dx, mass, zeros)
    _, rev, back, reverse_change, _ = path_forces(mesh, x+dx, -dx, mass, zeros)
    check(g-rev, "reversed path")
    check(pair-back, "reversed pair projection")
    check(change+reverse_change, "reversed interaction energy")
    work = np.sum(dx*pair.sum(axis=1))
    check(work, "rigid pair work")
    require(abs(change.sum()) > 1e-8, "common displacement must expose grid phase")
    try:
        integrated_rows(8, x, dx*20)
    except ValueError as exc:
        require("grid crossing" in str(exc), "wrong rejection")
    else:
        raise ValueError("multi-voxel drift was accepted")
    return dict(energy_change=float(change.sum()), reciprocal_work=float(work))


def interval(mesh, h, start, end):
    p, q = start[0]["dm"], end[0]["dm"]
    a, b = endpoint(mesh, *start, h/2), endpoint(mesh, *end, -h/2)
    budget = identity(mesh, a, b, h)["terms"]
    reference = particle.measure(mesh, a, b, p, q, h, budget["particle_residual"])
    require(reference["planes"] == 0, "outside single-voxel support")
    mass, x = p[:, 0], p[:, 1:4]
    first = cic(mesh.n, x) @ a["force"].T
    last = cic(mesh.n, q[:, 1:4]) @ b["force"].T
    dx = h*(p[:, 4:7]+0.5*h*first)
    spectral, g, pair, change, error = path_forces(mesh, x, dx, mass, (a["nodes"][0], b["nodes"][0]))
    check(spectral.sum(axis=1)-mass[:, None]*(first+last)/2, "original mean particle forces")
    # Keep both particle kicks, gas forces, positions and all mass transfers
    # fixed. This is a work diagnostic along the observed drift.
    kinetic = mass/2*np.sum((q[:, 4:7]-p[:, 4:7])*(q[:, 4:7]+p[:, 4:7]), axis=1)
    def dot(force):
        return np.sum(dx*force, axis=1)

    timing = kinetic-dot(spectral.sum(axis=1))
    gas_term = dot(spectral[:, -1]-g[:, -1])
    removable = dot((spectral[:, :-1]-pair).sum(axis=1))
    phase = dot((pair-g[:, :-1]).sum(axis=1))
    original = kinetic+change
    projected = original-removable
    check(projected-timing-gas_term-phase, "particle work split")
    check(original.sum()-reference["residual"], "independent total work")
    check(timing.sum()-reference["moment"], "kick work")
    check((gas_term+phase+removable).sum()-reference["force"], "path force work")
    check((h*(g-spectral).sum(axis=(0, 1)))-reference["impulse"], "independent directed impulse")
    impulse = h*(pair-spectral[:, :-1]).sum(axis=(0, 1))
    check(impulse, "reciprocal impulse")
    return dict(kick=float(timing.sum()), gas=float(gas_term.sum()),
                reciprocal_difference=float(removable.sum()), phase=float(phase.sum()),
                original=float(original.sum()), projected=float(projected.sum()),
                original_l1=float(abs(original).sum()), projected_l1=float(abs(projected).sum()),
                impulse_change=peak(impulse), pair_identity_error=error,
                gas_residual=float(budget["gas_residual"]))


def evaluate(law, raw):
    mesh, h = Mesh(8), contact.H
    require(h == 1/256, "gravity interval")
    snaps, legacy = records(raw, mesh)
    frames = []
    for frame, tag in zip(snaps, ("START", "CONTACT", "END"), strict=True):
        e, diagonal = frame["energy"]
        if law == "centroid":
            frame = dict(frame, rows=cic(mesh.n, gas.centroids(frame)))
            e = legacy[tag][0][13]
        else:
            frame["active"] = {"a": np.r_[frame["gas"][:, 19:22], frame["dm"][:, 7:10]]}
        frames.append((frame, np.ones(mesh.n**3), e, diagonal))
    return [interval(mesh, h, x, y) for x, y in zip(frames[:-1], frames[1:], strict=True)]


def main():
    index = json.loads((CONTACT/"index.json").read_bytes())
    raw = (CONTACT/"traces.json.gz").read_bytes()
    require(index["source"].startswith(CONTACT.name) and index["sha256"] == sha(raw)
            == "e636a67111a1306eec7fda0be994740a0c6536b60343697abf4330f85851caa6", "trace identity")
    for name in ("contact.py", "sample.py", "review.py", "../../topology-clocks/verify_gravity.py"):
        require(sha((HERE.parent/name).read_bytes()) == index["scripts"][name], name)
    archive = json.loads(gzip.decompress(raw))
    result = dict(source=index["source"], archive=sha(raw), rule=manufactured(),
                  plan=sha((HERE/"PAIR_PLAN.md").read_bytes()), reader=sha(Path(__file__).read_bytes()))
    laws = ("centroid", "volume")
    with ProcessPoolExecutor(4) as pool:
        jobs = {}
        for law, platform in product(laws, PLATFORMS):
            body = archive[platform][law].encode("ascii")
            receipt = index["cases"][law][platform]
            require(receipt["trace"] == sha(body) and receipt["status"] == 0, "contact receipt")
            jobs[law, platform] = pool.submit(evaluate, law, body)
        for law in laws:
            rows = {p: jobs[law, p].result() for p in PLATFORMS}
            result[law] = dict(rows, platform_error=compare(*rows.values()))
    result["improves_every_interval"] = all(
        abs(r["projected"]) < abs(r["original"]) and r["projected_l1"] < r["original_l1"]
        for law, p in product(laws, PLATFORMS) for r in result[law][p])
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
