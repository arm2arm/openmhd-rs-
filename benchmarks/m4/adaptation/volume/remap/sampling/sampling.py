"""Sparse retained gas shares and bounded tetrahedral CIC integration."""

from pathlib import Path
import sys

import numpy as np

VOLUME = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(VOLUME))
from sample import peak, require


def centroids(gas):
    return gas[:, :3] + gas[:, 3:6]


class Donors:
    """One sparse column and one unwrapped displacement per initial gas cell."""

    def __init__(self, count):
        self.ptr = np.arange(count + 1, dtype=np.int64)
        self.owner = np.arange(count, dtype=np.int64)
        self.share = np.ones(count)
        self.shift = np.zeros((count, 3))

    @property
    def nbytes(self):
        return sum(a.nbytes for a in (self.ptr, self.owner, self.share, self.shift))

    def column(self, j):
        part = slice(self.ptr[j], self.ptr[j + 1])
        return self.owner[part], self.share[part]

    def transfer(self, before, after):
        a, b = before["ids"], after["ids"]
        old, new = before["gas"][:, 8], after["gas"][:, 8]
        require(np.all(old > 0) and np.all(new > 0), "invalid edit mass")
        if a == b:
            require(np.array_equal(old, new), "mass change without an edit")
            return 0.
        require(len(set(a) ^ set(b)) == 1, "expected one edit")
        special, = set(a) ^ set(b)
        split = special in b
        dst = {key: i for i, key in enumerate(b)}
        shared = [(i, dst[key]) for i, key in enumerate(a) if key in dst]
        change = {i: (old[i] - new[k]) * (1 if split else -1) for i, k in shared}
        require(min(change.values()) >= -1e-14, "reversed transfer")
        moved = {i: max(0., v) for i, v in change.items()}

        ptr, owner, share = [0], [], []
        error = 0.
        for j in range(len(self.shift)):
            ii, vv = self.column(j)
            parts = {}
            for i, v in zip(ii, vv):
                if split:
                    parts[dst[a[i]]] = v
                    k = dst[special]
                    parts[k] = parts.get(k, 0.) + moved[i] * v / new[k]
                elif a[i] == special:
                    for src, k in shared:
                        if moved[src] > 0:
                            parts[k] = parts.get(k, 0.) + moved[src] * v / new[k]
                else:
                    k = dst[a[i]]
                    parts[k] = parts.get(k, 0.) + old[i] * v / new[k]
            mass = sum(new[k] * v for k, v in parts.items())
            require(mass > 0, "orphan donor")
            error = max(error, abs(float(mass - old[ii] @ vv)))
            for k, v in sorted(parts.items()):
                if v > 0:
                    owner.append(k)
                    share.append(v)
            ptr.append(len(owner))
        require(error <= 1e-13, ("donor mass", error))
        require(peak(np.bincount(owner, share, minlength=len(b)) - 1) <= 1e-12,
                "invalid share partition")
        self.ptr, self.owner = np.array(ptr, np.int64), np.array(owner, np.int64)
        self.share = np.array(share)
        return error

    def drift(self, before, after):
        require(before["ids"] == after["ids"], "owner change during drift")
        gas = before["gas"]
        dx = centroids(after["gas"]) - centroids(gas)
        dx -= np.rint(dx)
        require(peak(dx) < 0.1, "ambiguous centroid displacement")
        increments = np.empty_like(self.shift)
        for j in range(len(self.shift)):
            ii, shares = self.column(j)
            opening = gas[ii, 8] * shares
            require(opening.sum() > 0., "zero opening donor mass")
            increments[j] = opening @ dx[ii] / opening.sum()
        self.shift += increments

    def add(self, rows, donor, row, scratch):
        ii, share = self.column(donor)
        for i, value in zip(ii, share):
            np.multiply(row, value, out=scratch)
            rows[i] += scratch


class Fan:
    """Positive oriented tetrahedra in generator order. No stored subsite list."""

    def __init__(self, frame):
        gas, owner, t = frame["gas"], frame["owner"], frame["triangles"]
        require(owner[0] == 0 and owner[-1] == len(gas) - 1 and np.all(np.diff(owner) >= 0),
                "unordered fans")
        self.origin = gas[:, :3].copy()
        self.triangles = t
        self.ptr = np.searchsorted(owner, np.arange(len(gas) + 1))
        v = np.linalg.det(t) / 6
        require(v.min() >= -1e-16, "negative oriented volume")
        self.roundoff = int(np.count_nonzero(v < 0))
        v = np.maximum(0., v)
        total = np.bincount(owner, v, minlength=len(gas))
        require(np.all(total > 0) and peak(total - gas[:, 6]) < 1e-12, "fan volume")
        self.weight = v / total[owner]
        centroid = np.zeros_like(self.origin)
        np.add.at(centroid, owner, t.sum(axis=1) * (self.weight[:, None] / 4))
        require(peak(centroid - gas[:, 3:6]) < 1e-12, "fan centroid")

    @property
    def nbytes(self):
        return sum(a.nbytes for a in (self.origin, self.triangles, self.ptr, self.weight))


class Blocks:
    """At most one block of one donor is sampled at a time."""

    def __init__(self, n, rule, block=32):
        require(n > 0 and block > 0 and len(rule) > 0, "invalid block dimensions")
        self.n, self.rule, self.block = n, np.ascontiguousarray(rule), block
        size = block * len(rule)
        self.x = np.empty((size, 3))
        self.base = np.empty((size, 3), np.int64)
        self.index = np.empty(size, np.int64)
        self.node = np.empty(size, np.int64)
        self.mass = np.empty(size)
        self.complement = np.empty(size)
        self.row = np.empty(n**3)
        self.scratch = np.empty(n**3)
        self.peak_points = 0

    @property
    def nbytes(self):
        # Include the single temporary node vector returned by bincount.
        return sum(v.nbytes for v in vars(self).values() if isinstance(v, np.ndarray)) + self.row.nbytes

    def deposit(self, triangles, weights, origin):
        count = len(triangles) * len(self.rule)
        self.peak_points = max(self.peak_points, count)
        x, base = self.x[:count], self.base[:count]
        index, node = self.index[:count], self.node[:count]
        mass, complement = self.mass[:count], self.complement[:count]
        np.matmul(self.rule, triangles, out=x.reshape(len(triangles), len(self.rule), 3))
        x += origin
        np.remainder(x, 1., out=x)
        x *= self.n
        # The wrapped coordinates are nonnegative, so truncation gives floor.
        np.copyto(base, x, casting="unsafe")
        x -= base
        for corner in range(8):
            index.fill(0)
            mass.reshape(len(weights), -1)[:] = weights[:, None]
            mass /= len(self.rule)
            for k in (2, 1, 0):
                bit = (corner >> k) & 1
                np.add(base[:, k], bit, out=node)
                node %= self.n
                index *= self.n
                index += node
                if bit:
                    mass *= x[:, k]
                else:
                    np.subtract(1., x[:, k], out=complement)
                    mass *= complement
            self.row += np.bincount(index, mass, minlength=len(self.row))

    def rows(self, fan, count, donors=None):
        require(len(fan.origin) == (count if donors is None else len(donors.shift)),
                "wrong fan catalogue")
        result = np.zeros((count, self.n**3))
        for j, origin in enumerate(fan.origin):
            if donors is not None:
                origin = origin + donors.shift[j]
            self.row.fill(0)
            lo, hi = fan.ptr[j:j + 2]
            for start in range(lo, hi, self.block):
                part = slice(start, min(start + self.block, hi))
                self.deposit(fan.triangles[part], fan.weight[part], origin)
            require(abs(self.row.sum() - 1.) < 1e-11, "donor CIC partition")
            if donors is None:
                result[j] = self.row
            else:
                donors.add(result, j, self.row, self.scratch)
        require(np.min(result) >= 0 and peak(result.sum(axis=1) - 1.) < 1e-11,
                "owner CIC partition")
        return result
