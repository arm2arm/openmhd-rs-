"""Replay a volume assignment against the recorded polyhedra and PM field."""
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys
import numpy as np
from sample import Mesh, cic, force_comparisons, peak, require
from overlap import compare_edit

DT = 2.0**-20
FIELD = np.array([0.125, -0.0625, 0.25])


def parse(rows, mesh, count, label, tick):
    tag, name, t, n, ng, nd, capacity, deposited, diagonal = next(rows).split()
    require((tag, name, float(t), int(n), int(ng), int(nd)) ==
            ("FRAME", label, tick*DT, mesh.n, count, 64), "frame header")
    require(0 < int(capacity) <= 1_000_000, "node budget")
    gas = np.empty((count, 23))
    weights = np.zeros((count, mesh.n**3))
    owners, triangles, ids = [], [], []
    for i in range(count):
        kind, key, faces, size, *data = next(rows).split()
        require(kind == "GAS" and key not in ids and len(key) == 32 and
                len(data) == 23 and int(faces) >= 4, "gas identity")
        ids.append(key)
        gas[i] = data
        kind, *data = next(rows).split()
        require(kind == "ROW" and len(data) == 2*int(size) and data, "row size")
        idx, val = np.array(data[::2], int), np.array(data[1::2], float)
        require(0 <= idx[0] and idx[-1] < mesh.n**3 and np.all(np.diff(idx) > 0) and
                np.all(val > 0) and abs(val.sum()-1) < 1e-11, "node ordering or partition")
        weights[i, idx] = val
        for _ in range(int(faces)):
            tag, *values = next(rows).split()
            require(tag == "FACE" and len(values) >= 9, "polygon")
            v = np.array(values, float).reshape(-1, 3)
            for k in range(1, len(v)-1):
                owners.append(i)
                triangles.append([v[0], v[k], v[k+1]])
    dm = np.empty((64, 11))
    for j in range(64):
        kind, key, *data = next(rows).split()
        require(kind == "DM" and int(key, 16) == (98 << 64)+j and len(data) == 11,
                "particle identity")
        dm[j] = data
    require(np.isfinite(gas).all() and np.isfinite(dm).all() and
            np.all(gas[:, 6:9] > 0) and np.all(dm[:, 0] == 1/16), "primitive validity")
    nodes = int(np.count_nonzero(weights))
    require(nodes <= int(capacity) and ids == sorted(ids), "node or cell order")
    return dict(gas=gas, dm=dm, ids=ids, triangles=np.array(triangles), owner=np.array(owners),
                rows=weights, energy=np.array([deposited, diagonal], float),
                entries=nodes, bound=int(capacity))


def review(raw, mode, side):
    require(mode in ("fixed", "mixed", "resume", "off", "equal") and
            (side == 8 or (mode == "mixed" and side in (4, 16))), "unregistered case")
    mesh = Mesh(side)
    rows = iter(raw.decode("ascii").splitlines())
    errors, frames, budgets, digests = {}, [], [], []

    def bound(key, x, tol=1e-10):
        value = peak(x)
        require(np.isfinite(value) and value <= tol, (key, value, tol))
        errors[key] = max(value, errors.get(key, 0.))

    def frame(label, count, tick):
        r = parse(rows, mesh, count, label, tick)
        gas, dm, weights, energy = r["gas"], r["dm"], r["rows"], r["energy"]
        vol = gas[:, 6]
        bound("volume", vol.sum()-1, 1e-12)
        bound("uniform", (vol @ weights)*side**3-1)
        bound("mean_field", vol @ gas[:, 13:16]-FIELD, 1e-9)
        bound("pressure", gas[:, 7] - (2/3)*((gas[:, 12]-0.5*np.sum(gas[:, 9:12]**2,
              axis=1)/gas[:, 8])/vol-0.5*np.sum(gas[:, 13:16]**2, axis=1)))
        dark = cic(side, dm[:, 1:4])
        mass = np.r_[gas[:, 8], dm[:, 0]]
        f, potential = mesh.solve(np.concatenate((weights, dark)), mass)
        own = mesh.particle_self(dark, dm[:, 0])
        bound("potential_energy", energy-[0.5*(mass @ potential), 0.5*(dm[:, 0] @ own)])
        potential[count:] -= own
        bound("potential", potential-np.r_[gas[:, 22], dm[:, 10]])
        bound("acceleration", f-np.concatenate((gas[:, 19:22], dm[:, 7:10])))
        bound("net_force", mass @ f)
        div = np.sqrt(vol @ gas[:, 16:19]**2)
        compare = force_comparisons(mesh, gas, dark, r["triangles"], r["owner"], weights, f, mass)
        kinetic = 0.5*dm[:, 0] @ np.sum(dm[:, 4:7]**2, axis=1)
        totals = np.r_[gas[:, 8:13].sum(axis=0), dm[:, 0].sum(),
                       dm[:, 0] @ dm[:, 4:7], kinetic, energy]
        frames.append(dict(label=label, tick=tick, count=count, totals=totals.tolist(),
                           minimum_pressure=float(gas[:, 7].min()), div=div.tolist(),
                           comparison=compare, entries=r["entries"], bound=r["bound"]))
        return r["ids"], gas, dm, totals, weights

    prev = frame("START", 64, 0)
    initial = prev[3]
    require(initial[9] == 0, "initial kinetic energy")
    require([int(i, 16) for i in prev[0]] == [(40 << 64)+i for i in range(64)], "initial owners")
    for tick in range(4):
        count = 64 if mode == "fixed" else 65-tick % 2
        ids, g0, d0, a, current = frame("EDIT", count, tick)
        old_ids, old_gas, old_dm, prev_total, prior = prev
        bound("edit", a[:10]-prev_total[:10])
        require(np.array_equal(old_dm, d0) if mode == "fixed" else
                np.array_equal(old_dm[:, :7], d0[:, :7]), "edit moved particles")
        if mode == "fixed":
            require(ids == old_ids and np.array_equal(g0, old_gas), "spurious edit")
        elif tick % 2 == 0:
            require(set(old_ids) < set(ids), "missing split")
        else:
            require(set(old_ids) > set(ids), "missing merge")
        tag, *record = next(rows).split()
        steps, mixed, gcl, projection, gas_work, dm_work, residual = np.array(record, float)
        require(tag == "KDK" and steps == (1 if mode == "equal" else 4) and
                (mixed > 0) == (mode != "equal") and int(mixed) == mixed and mixed >= 0 and
                0 <= gcl <= 1e-12 and 0 <= projection <= 1e-9 and 0 <= residual <= 1e-10,
                ("KDK", record))
        prev = frame("END", count, tick+1)
        new_ids, g1, d1, b, _ = prev
        require(new_ids == ids, "edit during hydro")
        bound("mass", b[[0, 5]]-initial[[0, 5]])
        bound("momentum", (b[1:4]+b[6:9])-(initial[1:4]+initial[6:9]))
        bound("applied", b[[4, 9]]-a[[4, 9]]-[gas_work, dm_work])
        scale = 0 if mode == "off" else 0.5*DT
        h0, h1 = scale*g0[:, 19:22], scale*g1[:, 19:22]
        v0, v1 = g0[:, 9:12]/g0[:, 8:9], g1[:, 9:12]/g1[:, 8:9]
        w0 = g0[:, 8] @ np.sum((v0+0.5*h0)*h0, axis=1)
        w1 = g1[:, 8] @ np.sum((v1-0.5*h1)*h1, axis=1)
        bound("gas_kicks", gas_work-w0-w1)
        mid = d0[:, 4:7]+scale*d0[:, 7:10]
        bound("particle_drift", (d0[:, 1:4]+DT*mid) % 1-d1[:, 1:4])
        bound("particle_kicks", mid+scale*d1[:, 7:10]-d1[:, 4:7])
        jump = a[10]-prev_total[10]
        drift = (b-a)[[4, 9, 10]].sum()-(b[11]-a[11])
        budgets.append(dict(mixed=int(mixed), jump=float(jump), drift=float(drift),
                            projection=float(projection), gcl=float(gcl), work=[gas_work, dm_work]))
        if mode != "fixed":
            budgets[-1]["overlap"] = compare_edit(mesh, (old_ids, old_gas, old_dm, prior),
                                                 (ids, g0, d0, current), jump)
        line = next(rows)
        require(re.fullmatch(r"HASH \[(?:[0-9a-f]{2}, ){31}[0-9a-f]{2}\]", line), "hash")
        digests.append(line[6:-1].replace(", ", ""))
    require(not list(rows) and len(set(digests)) == 4, "trailing data or repeated checkpoint")
    work = np.array([b["work"] for b in budgets])
    require((prev[3][9] == 0 and peak(work) == 0) if mode == "off" else
            (prev[3][9] > 0 and peak(work[:, 0]) > 0), "gravity activity")
    rms = {k:np.sqrt(np.mean(np.square([f["comparison"][k] for f in frames]), axis=0)).tolist()
           for k in frames[0]["comparison"]}
    passed = bool(np.all(np.array(rms["256"][:2]) < rms["4"][:2]))
    total_change = float(np.sum((prev[3]-initial)[[4, 9, 10]])-(prev[3][11]-initial[11]))
    bound("drift_partition", sum(b["jump"]+b["drift"] for b in budgets)-total_change)
    return dict(trace=hashlib.sha256(raw).hexdigest(), mode=mode, side=side, errors=errors,
                spatial_pass=passed, rms=rms, energy_change=total_change,
                budgets=budgets, frames=frames, hashes=digests)


if __name__ == "__main__":
    path, mode, side = sys.argv[1:]
    result = review(gzip.decompress(Path(path).read_bytes()), mode, int(side))
    print(json.dumps(result, indent=2, allow_nan=False))
