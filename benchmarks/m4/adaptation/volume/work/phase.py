"""Common-phase average of the periodic CIC pair energy, on prescribed paths only."""
from concurrent.futures import ProcessPoolExecutor
import gzip
from itertools import product
import json
from pathlib import Path

import numpy as np

from pair_work import fields
from replay import CONTACT, PLATFORMS, Mesh, check, cic, compare, contact, records, require, sha
from sample import peak
from verify_pair import REFERENCE

HERE = Path(__file__).resolve().parent
OFFSETS = np.array(list(product(range(-1, 3), repeat=3)))


def average(mesh, d, masses):
    """Energy and force on the first member for displacements x_i - x_j."""
    u = mesh.n*d[:, None, :]
    node = np.floor(u).astype(int)+OFFSETS
    x, y, z = (node % mesh.n).transpose(2, 0, 1)
    green = mesh.green[z, y, x]*masses[:, None]
    # The autocorrelation of a linear hat is a centred cubic B-spline.
    t = u-node
    a = abs(t)
    w = np.where(a < 1, 2/3-t*t+0.5*a**3, (2-a)**3/6)
    dw = np.where(a < 1, -2*t+1.5*t*a, -0.5*np.sign(t)*(2-a)**2)
    basis = w.prod(axis=2)
    grad = dw*np.roll(w, 1, axis=2)*np.roll(w, -1, axis=2)
    check(basis.sum(axis=1)-1, "partition of unity")
    check(grad.sum(axis=1), "zero derivative on constants")
    return (np.sum(green*basis, axis=1),
            -mesh.n*np.einsum("ij,ijk->ik", green, grad))


def deposited(mesh, x, mass):
    # Solve with just particle j as source. Sample the resulting potential
    # at i to exclude both diagonal terms without a subtraction.
    _, phi = mesh.solve(cic(mesh.n, x), np.array([0., mass[1]]))
    return mass[0]*phi[0]


def quadrature(mesh, x, mass):
    def axis(coord):
        cuts = np.unique(np.r_[0., 1., 1-(mesh.n*coord % 1)])
        for a, b in zip(cuts[:-1], cuts[1:], strict=True):
            for sign in (-1, 1):
                yield ((a+b)/2+sign*(b-a)/np.sqrt(12))/mesh.n, (b-a)/2

    total = 0.
    for sample in product(*(axis(c) for c in x.T)):
        displacement, weights = np.array(sample).T
        total += np.prod(weights)*deposited(mesh, x+displacement, mass)
    return total


def translated(n):
    mesh = Mesh(n)
    x = np.array([[0.16, 0.17, 0.21], [0.30, 0.19, 0.22]])
    mass = np.array([0.125, 0.25])

    def value(p):
        return average(mesh, p[:1]-p[1:], mass[:1]*mass[1])

    u, f = value(x)
    e, g = value(x[::-1])
    check(e-u, "label exchange")
    check(f+g, "reciprocal force")
    e, g = value((x+[0.79, 0.82, 0.78]) % 1)
    check(e-u, "wrapped energy")
    check(g-f, "wrapped force")
    direct = quadrature(mesh, x, mass)
    err = check(direct-u, "independent phase integral")
    h = 1e-5
    gradient = []
    for axis in np.eye(3):
        du = np.vstack([h*axis, np.zeros(3)])
        values = [value(x+k*du)[0][0] for k in (-2, -1, 1, 2)]
        gradient.append(np.dot(values, [1, -8, 8, -1])/(12*h))
    fd = peak(gradient+f)
    require(fd <= 1e-8, "negative gradient")
    excursions = []
    variation = 0.
    for axis in np.vstack((np.eye(3), np.ones(3))):
        energies = []
        for s in np.linspace(0, 1, 33):
            pos = x+s*axis/n
            energies.append(deposited(mesh, pos, mass))
            e, g = value(pos)
            variation = max(variation, check(e-u, "mean energy"), check(g-f, "mean force"))
        check(energies[-1]-energies[0], "grid period")
        excursions.append(float(np.ptp(energies)))
    require(min(excursions) > 1e-8, "raw grid-phase signal")
    change = deposited(mesh, x+[0.014, -0.013, 0.007], mass)-deposited(mesh, x, mass)
    return dict(raw_excursions=excursions, change=float(change), energy=float(u[0]),
                force=f[0].tolist(), phase_error=variation, quadrature_error=err, fd_error=fd)


def path_force(mesh, d, delta, masses):
    """Integrate a tensor cubic's gradient, degree ≤8 between relative knots."""
    owner, mid, width = [], [], []
    for i, (start, step) in enumerate(zip(mesh.n*d, mesh.n*delta, strict=True)):
        cuts = {0., 1.}
        for a, b in zip(start, step, strict=True):
            lo, hi = sorted((a, a+b))
            for k in range(int(np.floor(lo))+1, int(np.ceil(hi))):
                cuts.add((k-a)/b)
        bounds = sorted(cuts)
        for a, b in zip(bounds[:-1], bounds[1:], strict=True):
            owner.append(i)
            mid.append((a+b)/2)
            width.append((b-a)/2)
    width = np.array(width)
    total = np.zeros_like(d)
    for s, w in zip(*np.polynomial.legendre.leggauss(5), strict=True):
        pos = d[owner]+(mid+s*width)[:, None]*delta[owner]
        _, f = average(mesh, pos, masses[owner])
        np.add.at(total, owner, (w*width)[:, None]*f)
    return total, len(owner)-len(d)


def interval(mesh, p, q, dx, baseline):
    mass = p[:, 0]
    require(len(p) == 64 and np.array_equal(mass, q[:, 0]), "particle census")
    i, j = np.triu_indices(len(p), k=1)
    weights = mass[i]*mass[j]
    x = p[:, 1:4]
    check((x+dx) % 1-q[:, 1:4], "unwrapped particle drift")
    d, delta = x[i]-x[j], dx[i]-dx[j]
    raw, mean, acceleration = [], [], []
    for pos in (x, x+dx):
        rows = mass[:, None]*cic(mesh.n, pos)
        phi, g = fields(mesh, rows)
        spectral = np.einsum("in,jan->ija", rows, g)
        check(spectral+spectral.swapaxes(0, 1), "spectral action and reaction")
        raw.append(((rows @ phi.T)[i, j], spectral[i, j]))
        e, f = average(mesh, pos[i]-pos[j], weights)
        mean.append((e, f))
        result = np.zeros_like(pos)
        np.add.at(result, i, f)
        np.add.at(result, j, -f)
        check(result.sum(axis=0), "averaged total force")
        acc = (result-spectral.sum(axis=1))/mass[:, None]
        acceleration.append(float(np.sqrt(np.mean(np.sum(acc**2, axis=1)))))

    def defect(samples):
        (u, a), (v, b) = samples
        return v-u+np.sum(delta*(a+b)/2, axis=1)

    before, after = defect(raw), defect(mean)
    check(before.sum()-baseline["phase"]-baseline["reciprocal_difference"], "old pair defect")
    force, knots = path_force(mesh, d, delta, weights)
    err = check(mean[1][0]-mean[0][0]+np.sum(delta*force, axis=1), "pair work identity")
    return dict(pairs=len(i), knots=knots, path_error=err, rms_acceleration_change=acceleration,
                original=float(before.sum()), averaged=float(after.sum()),
                original_l1=float(abs(before).sum()), averaged_l1=float(abs(after).sum()))


def measure(raw, law, baseline):
    mesh = Mesh(8)
    states, _ = records(raw, mesh)
    drifts = []
    for frame in states[:-1]:
        p, gas = frame["dm"], frame["gas"]
        weights = frame["rows"] if law == "volume" else cic(mesh.n, gas[:, :3]+gas[:, 3:6])
        rows = np.vstack([weights, cic(mesh.n, p[:, 1:4])])
        g, _ = mesh.solve(rows, np.r_[gas[:, 8], p[:, 0]])
        drifts.append(contact.H*(p[:, 4:7]+0.5*contact.H*g[len(gas):]))
    return [interval(mesh, p["dm"], q["dm"], dx, b)
            for p, q, dx, b in zip(states[:-1], states[1:], drifts, baseline, strict=True)]


def main():
    old = REFERENCE.read_bytes()
    require(sha(old) == "38ef13b45c28afad54a544f05a91ec7d9fab3fa67b9749fcfcfa2545cd0ac254", "baseline")
    ref = json.loads(old)
    raw = (CONTACT/"traces.json.gz").read_bytes()
    require(sha(raw) == ref["archive"], "paths")
    archive = json.loads(gzip.decompress(raw))
    result = dict(pair=sha(old), plan=sha((HERE/"PHASE_PLAN.md").read_bytes()),
                  reader=sha(Path(__file__).read_bytes()))
    laws = ("centroid", "volume")
    with ProcessPoolExecutor(4) as pool:
        jobs = {(law, p): pool.submit(measure, archive[p][law].encode("ascii"), law, ref[law][p])
                for law, p in product(laws, PLATFORMS)}
        sizes = (4, 8, 16)
        result["translation"] = {str(n): r for n, r in zip(sizes, pool.map(translated, sizes), strict=True)}
        check(result["translation"]["8"]["change"]-ref["rule"]["energy_change"], "original pair")
        for law in laws:
            rows = {p: jobs[law, p].result() for p in PLATFORMS}
            result[law] = dict(rows, platform_error=compare(*rows.values()))
    result["improves_every_interval"] = all(
        abs(r["averaged"]) < abs(r["original"]) and r["averaged_l1"] < r["original_l1"]
        for law, p in product(laws, PLATFORMS) for r in result[law][p])
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
