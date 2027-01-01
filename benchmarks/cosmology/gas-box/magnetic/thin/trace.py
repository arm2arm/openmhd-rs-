"""Read the 32³ native and AREPO archives. See DIAGNOSTICS.md."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import field
import frozen

WIDTH, SEED = field.WIDTH, 1e-14
GAUSS = 1 / np.sqrt(4 * np.pi * 1.98841e43 * 1e10 / 3.0856776e24**3)
EDGES = field.EDGES[:4]
ROWS = HERE.parent / "rows"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def potential(path, a, n):
    raw = path.with_suffix(".field").read_bytes()
    assert raw[:8] in (b"carryA06", b"carryA07") and raw[8:40].hex() == digest(path)
    assert raw[-32:] == hashlib.sha256(raw[:-32]).digest()
    assert int.from_bytes(raw[144:152], "little") == n
    unit = np.sqrt(a) * SEED * GAUSS
    mean = np.frombuffer(raw, "<f8", 3, 112) / unit
    values = np.frombuffer(raw, "<f8", 3*n, 152).reshape(n, 3) / unit
    energy = np.frombuffer(raw, "<f8", n, 152 + 24*n).sum() / unit**2
    return values, mean, energy


def sheet(first, last):
    # frozen.py with empty early bins retained. IC positions set the lattice phase.
    ids, q, width = frozen.dark(first)
    same, x, box = frozen.dark(last)
    n = 32
    assert width == box == WIDTH and len(q) == n**3 and np.array_equal(ids, same)
    step = width / n
    phase = np.angle(np.exp(2j * np.pi * q / step).mean(0)) / (2 * np.pi)
    sites = np.rint(q / step - phase).astype(int) % n
    order = np.ravel_multi_index(sites.T, (n,)*3)
    assert len(np.unique(order)) == len(x)
    place = np.empty_like(x)
    place[order] = x
    place = place.reshape(n, n, n, 3)
    change = np.empty((n, n, n, 3, 3))
    for axis in range(3):
        apart = np.roll(place, -1, axis) - np.roll(place, 1, axis)
        change[..., axis] = ((apart + width/2) % width - width/2) / (2*step)
    det = np.linalg.det(change)
    size = np.linalg.norm(change[..., 2], axis=-1) / np.abs(det)
    return 1/det, size


def refit(gas, values, mean):
    centers = gas["place"] % WIDTH
    h = np.cbrt(gas["volume"])
    tree = cKDTree(centers, boxsize=WIDTH)
    wave = 2*np.pi*4/WIDTH
    data = np.column_stack((values, np.sin(wave*centers[:, 0])/wave))
    result = np.empty((len(h), 4))
    for start in range(0, len(h), 1024):
        rows = slice(start, start+1024)
        _, near = tree.query(centers[rows], k=32, workers=4)
        delta = centers[near] - centers[rows, None]
        delta = (delta + WIDTH/2) % WIDTH - WIDTH/2
        x, y, z = (delta/h[rows, None, None]).transpose(2, 0, 1)
        basis = np.stack((np.ones_like(x), x, y, z, x*x, y*y, z*z, x*y, x*z, y*z), -1)
        w = 1/(1+x*x+y*y+z*z)
        q, r = np.linalg.qr(w[..., None]*basis)
        rhs = q.transpose(0, 2, 1) @ (w[..., None]*data[near])
        dx, dy, dz = (np.linalg.solve(r, rhs)[:, 1:4]/h[rows, None, None]).transpose(1, 2, 0)
        result[rows, :3] = mean + np.stack((dy[2]-dz[1], dz[0]-dx[2], dx[1]-dy[0]), -1)
        result[rows, 3] = dx[3]
    return np.linalg.norm(result[:, :3], axis=1), result[:, 3], np.cos(wave*centers[:, 0])


def density(gas):
    return gas["mass"]/gas["volume"]/(gas["mass"].sum()/WIDTH**3)


def trace(native, arepo, candidate=False, incomplete=False):
    first = arepo / "ics.hdf5"
    states = sorted(native.glob("a-*.bin"))
    snapshots = [first, *sorted(arepo.glob("snap_*.hdf5"))]
    assert len(snapshots) == 13
    if incomplete:
        assert candidate and 1 <= len(states) < 13
    else:
        assert len(states) == 13
    if not candidate:
        assert digest(native/"history.tsv") == digest(ROWS/"magnetic-32-history.tsv")
    epochs = []
    for k, (path, other) in enumerate(zip(states, snapshots)):
        assert path.with_suffix(".field").read_bytes()[:8] == (b"carryA07" if candidate else b"carryA06")
        state, b = field.ours(path, SEED)
        gas, a = state["gas"], state["a"]
        size = np.linalg.norm(b, axis=1)
        values, mean, energy = potential(path, a, len(size))
        local, wave, exact = refit(gas, values, mean)
        over, frozen_size = sheet(first, other)
        if k:
            ref, rb, div = field.arepo(other, SEED)
            # AREPO places requested outputs on its time bins (MaxSizeTimestep=0.005).
            assert abs(np.log(a / ref["a"])) <= 0.005, (a, ref["a"])
        else:
            assert np.max(np.abs(b - [0, 0, 1])) < 1e-12
            assert np.array_equal(values, np.zeros_like(values))
            ref, rb = state, b
        volume = gas["volume"]
        entry = dict(a=a, reference_a=ref["a"], step=state["steps"], mean=mean.tolist(),
                     peak=float(size.max()), peak_density=float(density(gas)[size.argmax()]),
                     volume_mean=float((volume @ size)/volume.sum()),
                     mass_mean=float((gas["mass"] @ size)/gas["mass"].sum()),
                     energy_error=float(0.5*(volume*size**2).sum()/energy-1),
                     sha256={p.name: digest(p) for p in (path, path.with_suffix(".field"),
                             path.with_name(path.name.replace("a-", "b-")), other)}, bins=[])
        for i, (low, high) in enumerate(zip(EDGES[:-1], EDGES[1:])):
            here, there, dark = [(low <= d) & (d < high) for d in (density(gas), density(ref["gas"]), over)]
            row = dict(n=[int(m.sum()) for m in (here, there, dark)])
            if here.any():
                mass = gas["mass"][here]
                row.update(native=field.middle(size[here], mass)[1],
                           unweighted=float(np.median(size[here])),
                           local=field.middle(local[here], mass)[1],
                           wave_gain=float((wave[here] @ exact[here])/(exact[here] @ exact[here])))
            if there.any():
                row.update(arepo=field.middle(np.linalg.norm(rb[there], axis=1), ref["gas"]["mass"][there])[1])
            if dark.any():
                row.update(frozen=float(np.median(frozen_size[dark])))
            if k == 12:
                target = json.loads((ROWS/"frozen-32.json").read_text())[i]
                assert row["n"][2] == target["places"] and abs(row["frozen"] - target["field"][1]) < 1e-10
            if min(row["n"]) >= 20:
                f = row["native"]/row["frozen"]
                row["factor"] = max(f, 1/f)
            entry["bins"].append(row)
        epochs.append(entry)
        print(k, a, entry["bins"], flush=True)
    if incomplete:
        return dict(complete=False, admission=False, epochs=epochs)
    for result, target in zip((field.measure(state, b), field.measure(ref, rb, div)),
                              json.loads((ROWS/"field-32.json").read_text()).values()):
        if candidate and "divergence" not in result:
            continue
        for key in ("volume_mean", "mass_mean", "peak"):
            np.testing.assert_allclose(result[key], target[key], rtol=2e-6)
        assert [x["cells"] for x in result["bins"]] == [x["cells"] for x in target["bins"]]
        np.testing.assert_allclose([x["field"] for x in result["bins"]],
                                   [x["field"] for x in target["bins"]], rtol=2e-6)
    return epochs


if __name__ == "__main__":
    folder, other, output = map(Path, sys.argv[1:4])
    mode = sys.argv[4:]
    assert mode in ([], ["candidate"], ["incomplete"])
    result = trace(folder, other, bool(mode), mode == ["incomplete"])
    output.write_text(json.dumps(result, indent=1, allow_nan=False) + "\n")
