"""Translate each species by exactly one PM cell, with and without b."""
import numpy as np
from frozen import check, evaluate, normalized, peak


def displacements(mesh, frame, factors, fixed):
    n = mesh.n
    count = len(frame["gas"])

    def shift(a, axis):
        # Flattened with x-fastest indexing in both implementations.
        cube = a.reshape(-1, n, n, n)
        return np.roll(cube, 1, axis=3-axis).reshape(a.shape)

    def difference(before, after, control):
        delta = after["a"]-before["a"]
        energy = abs(float(after["energy"]-before["energy"]))
        if control:
            check(delta, "translated acceleration")
            check(energy, "translated energy")
        return [peak(delta), energy]+[float(np.mean(np.sum(r*r, axis=1)))
                                       for r in (delta[:count], delta[count:])]

    w = frame["rows"]
    ref = evaluate(mesh, frame, w)
    initial = frame["active"]
    result = []
    for axis in range(3):
        dm = frame["dm"].copy()
        dm[:, 1+axis] = (dm[:, 1+axis]+1/n) % 1
        moved = dict(frame, dm=dm)
        v = shift(w, axis)
        row = dict(volume=difference(ref, evaluate(mesh, moved, v), True))
        if factors is None:
            transported = shift(frame["assigned"], axis)
        else:
            transported = normalized(v, shift(factors, axis))
            pinned = evaluate(mesh, moved, normalized(v, factors))
            row["stationary"] = difference(initial, pinned, fixed)
        row["transported"] = difference(initial, evaluate(mesh, moved, transported), True)
        result.append(row)
    return result


def summarize(rows):
    results = {}
    for key in rows[0]:
        a = np.array([row[key] for row in rows])
        results[key] = dict(max_force=float(a[:, 0].max()), max_energy=float(a[:, 1].max()),
                            rms=np.sqrt(a[:, 2:].mean(axis=0)).tolist())
    return results
