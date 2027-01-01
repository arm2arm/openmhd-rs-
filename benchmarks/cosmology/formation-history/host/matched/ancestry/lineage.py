"""Dark identity and mass partitions. All internal arrays use zero-based initial rows."""
from collections import Counter
from fractions import Fraction
import gzip
from hashlib import sha256
from math import ceil, log
from pathlib import Path
import struct

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from cosmic_groups import Neighbors, require

WIDTH = 50.
FB = .0482/.308
INITIAL = 1/64
TOL = 1e-12


def epoch(a, b):
    require(a > 0 and b > 0 and abs(log(a/b)) <= .005, "unpaired epochs")


def permutation(ids, n):
    ids = np.asarray(ids)
    require(ids.shape == (n,) and ids.dtype.kind in "ui", "dark ID format")
    sequence = np.argsort(ids)
    require(np.array_equal(ids[sequence], np.arange(n+1, 2*n+1)), "dark ID permutation")
    return sequence


def native(raw, n, first):
    require(len(raw) == 48+184*n, "unrefined gas layout")
    head = struct.unpack_from("<6d", raw)
    require(head[4:] == (n, n) and INITIAL <= head[0] <= 1, "native epoch or counts")
    if first:
        require(head[:3] == (INITIAL, 0., 0.), "native opening")
    dark = np.frombuffer(raw, "<f8", 7*n, 48+128*n).reshape(n, 7)
    require(np.isfinite(dark).all() and (dark[:, 0] > 0).all(), "native particles")
    require(((0 <= dark[:, 1:4]) & (dark[:, 1:4] < WIDTH)).all(), "native positions")
    return head[0], dark


def tracked(initial, current, companion, n):
    """DXID0001 labels belong to one exact native opening and one exact snapshot."""
    native(initial, n, True)
    a, dark = native(current, n, False)
    require(companion is not None and len(companion) == 112+4*n, "missing or short companion")
    require(companion[:16] == struct.pack("<8sQ", b"DXID0001", n)
            and sha256(companion[:-32]).digest() == companion[-32:], "companion checksum")
    require(sha256(initial).digest() == companion[16:48]
            and sha256(current).digest() == companion[48:80], "companion state binding")
    order = permutation(np.frombuffer(companion, "<u4", n, 80), n)
    if a == INITIAL:
        require(current == initial and np.array_equal(order, np.arange(n)), "origin order")
    return a, dark[order], order


def away(x):
    return x-WIDTH*np.rint(x/WIDTH)


def unsplit(dark, side):
    return (dark[:, 1:4] - .5*FB*WIDTH/side) % WIDTH


def partition(parent, n):
    require(parent.shape == (8*n,) and parent.dtype.kind in "ui"
            and np.min(parent) >= 0 and np.max(parent) < n
            and np.all(np.bincount(parent.astype(np.int64), minlength=n) == 8),
            "eight children required per parent")


def validate_parent(parent, coarse, fine, side):
    """Verify the original grouped data without using the growing-mode estimate."""
    n = side**3
    partition(parent, n)
    order = np.argsort(parent, kind="stable").reshape(n, 8)
    masses = fine[order, 0]
    joined = masses.sum(axis=1)
    weights = masses[:, :, None]/joined[:, None, None]
    dx = away(unsplit(fine, 2*side)[order]-unsplit(coarse, side)[:, None, :])
    dv = fine[order, 4:] - coarse[:, None, 4:]
    errors = dict(mass_relative=float(abs(joined/coarse[:, 0]-1).max()),
                  comoving_mpc_h=float(abs((dx*weights).sum(axis=1)).max()),
                  canonical_km_s=float(abs((dv*weights).sum(axis=1)).max()))
    require(all(x <= TOL for x in errors.values()), "parent conservation")
    return errors


def parents(coarse, fine, side):
    def lattice(dark, grid):
        x = unsplit(dark, grid)
        guess = x-dark[:, 4:]/(100*np.sqrt(.308/64))
        ijk = np.floor(guess*side/WIDTH+.125).astype(int) % side
        return np.ravel_multi_index(ijk.T, (side,)*3)
    slots = lattice(coarse, side)
    require(np.array_equal(np.sort(slots), np.arange(side**3)), "ambiguous coarse lattice")
    parent = np.argsort(slots)[lattice(fine, 2*side)]
    return parent, validate_parent(parent, coarse, fine, side)


def components(positions, side):
    """Input is already in ID order, so the first row is the lowest ID."""
    n = side**3
    require(positions.shape == (n, 3) and np.isfinite(positions).all(), "periodic positions")
    x = positions % WIDTH
    pairs = cKDTree(x, boxsize=WIDTH).query_pairs(.2*WIDTH/side, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs), dtype=bool), pairs.T), (n, n))
    count, groups = connected_components(graph, directed=False)
    first = np.full(count, n)
    np.minimum.at(first, groups, np.arange(n))
    labels = first[groups]
    other = Neighbors([(1., p) for p in x.tolist()], WIDTH)
    require(np.array_equal(labels, other.labels), "independent connectivity")
    return labels


def pack(values, stride, path):
    """Compress deltas from a known row counter. There is no identity assumption."""
    raw = values.astype("<u4").tobytes()
    deltas = np.bitwise_xor(values, np.arange(len(values))//stride)
    data = gzip.compress(deltas.astype("<u4").tobytes(), mtime=0)
    Path(path).write_bytes(data)
    return dict(count=len(values), stride=stride, sha256=sha256(data).hexdigest(),
                values_sha256=sha256(raw).hexdigest())


def unpack(record, path):
    data = Path(path).read_bytes()
    require(sha256(data).hexdigest() == record["sha256"], "compressed map")
    deltas = np.frombuffer(gzip.decompress(data), "<u4")
    require(len(deltas) == record["count"] and record["stride"] in (1, 8), "map size")
    values = np.bitwise_xor(deltas, np.arange(len(deltas))//record["stride"])
    require(sha256(values.astype("<u4").tobytes()).hexdigest() == record["values_sha256"],
            "uncompressed map")
    return values


def strict_floors(count, m0, m1):
    m0, m1 = Fraction(m0), Fraction(m1)
    floor = max(count*m0, 8*count*m1)
    return ceil(floor/m0), ceil(floor/m1)


class Overlap:
    """One unit is one fine particle, equivalently one eighth of a coarse particle."""
    def __init__(self, coarse, fine, parent):
        self.n = n = len(coarse)
        partition(parent, n)
        require(len(fine) == 8*n, "fine catalogue")
        for labels in (coarse, fine):
            require(labels.ndim == 1 and np.all((0 <= labels) & (labels <= np.arange(len(labels))))
                    and np.array_equal(labels[labels], labels), "minimum-ID labels")
        self.coarse = Counter(coarse.tolist())
        self.fine = Counter(fine.tolist())
        self.table = Counter(zip(coarse[parent].tolist(), fine.tolist(), strict=True))
        # Independent sparse integer reduction in a different order.
        children = np.argsort(parent, kind="stable").reshape(n, 8)
        codes = coarse.astype(np.int64)[:, None]*(8*n)+fine[children]
        keys, counts = np.unique(codes, return_counts=True)
        other = {divmod(k, 8*n): v for k, v in zip(keys.tolist(), counts.tolist(), strict=True)}
        require(self.table == other, "overlap reduction")
        rows, cols = Counter(), Counter()
        for (c, f), amount in self.table.items():
            rows[c] += amount
            cols[f] += amount
        require(cols == self.fine and rows == {k: 8*v for k, v in self.coarse.items()}
                and sum(cols.values()) == 8*n, "mass partition")

    def pair(self, c, f):
        n = self.table[c, f]
        left, right = 8*self.coarse[c], self.fine[f]
        return dict(coarse_id=c+self.n+1, fine_id=f+8*self.n+1,
                    coarse_count=left//8, fine_count=right, shared_children=n,
                    missing_children=left-n, interlopers=right-n,
                    deficit=(left-n)/left, interloper_fraction=(right-n)/right,
                    reciprocal_majority=2*n > max(left, right))

    def selection(self, min_coarse, min_fine):
        left = {c for c, v in self.coarse.items() if v >= min_coarse}
        right = {f for f, v in self.fine.items() if v >= min_fine}
        totals = [[0, 0], [0, 0]]
        candidates, selected = [], Counter()
        for (c, f), amount in self.table.items():
            totals[int(c in left)][int(f in right)] += amount
            if c in left and f in right:
                selected[f] += amount
                if 2*amount > max(8*self.coarse[c], self.fine[f]):
                    candidates.append((c, f))
        matches = []
        for c, f in sorted(candidates):
            row = self.pair(c, f)
            row.update(interlopers_from_selected=selected[f]-row["shared_children"],
                       interlopers_from_below_cut=self.fine[f]-selected[f])
            matches.append(row)
        unmatched_c = sorted(left.difference(c for c, f in candidates))
        unmatched_f = sorted(right.difference(f for c, f in candidates))
        require(len(matches)+len(unmatched_c) == len(left)
                and len(matches)+len(unmatched_f) == len(right), "ambiguous match")
        return dict(cuts=[min_coarse, min_fine], eligible=[len(left), len(right)],
                    selection_matrix=totals, pairs=matches,
                    matched_children=sum(m["shared_children"] for m in matches),
                    unmatched_coarse=[[c+self.n+1, self.coarse[c]] for c in unmatched_c],
                    unmatched_fine=[[f+8*self.n+1, self.fine[f]] for f in unmatched_f])


def descendant(labels, leader, final):
    require(len(labels) == len(final), "descendant rows")
    members = np.flatnonzero(labels == leader)
    counts = sorted(Counter(final[members].tolist()).items(), key=lambda row: (-row[1], row[0]))
    winner, best = counts[0]
    second = counts[1][1] if len(counts) > 1 else 0
    size = int(np.sum(final == winner))
    return dict(leader=winner+len(labels)+1, initial_count=len(members), final_count=size,
                retained=best, second=second, unique=best > second,
                retained_fraction=best/len(members), contribution=best/size)
