"""One REANA workflow per method. Native fixture files come from debeb45f0."""
import gzip
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from lineage import (FB, WIDTH, Overlap, away, components, descendant, epoch, native, pack,
                     parents, permutation, strict_floors, tracked, unpack, validate_parent)
from measure import compare


class Controls(unittest.TestCase):
    def test_native(self):
        def read(name):
            return gzip.decompress(Path(name+".gz").read_bytes())
        initial = read("a-0.0156.bin")
        current = read("a-0.0157.bin")
        companion = read("a-0.0157.bin.ids")
        n = 16**3
        a, dm, rows = tracked(initial, current, companion, n)
        self.assertEqual(a, .0157)
        self.assertEqual(np.count_nonzero(rows != np.arange(n)), 4094)
        start = native(initial, n, True)[1]
        delta = np.linalg.norm(away(dm[:, 1:4]-start[:, 1:4]), axis=1)
        self.assertLess(float(delta.max()), .003)
        self.assertGreater(float(delta.max()), .0027)
        print("rows moved", int((rows != np.arange(n)).sum()), "max Mpc/h", float(delta.max()))
        duplicate = companion[:80]+companion[84:88]+companion[84:-32]
        wrong = initial[:64]+bytes([initial[64] ^ 1])+initial[65:]
        for first, last, sidecar in [(initial, current, None), (wrong, current, companion),
                                     (initial, initial, companion), (initial, current, companion[:-1]),
                                     (initial, current, companion[:-1]+bytes([companion[-1]^1])),
                                     (initial, current, duplicate+sha256(duplicate).digest())]:
            with self.assertRaises(ValueError):
                tracked(first, last, sidecar, n)

    def test_rows(self):
        ids = np.array([8, 6, 5, 7])
        self.assertEqual(permutation(ids, 4).tolist(), [2, 1, 3, 0])
        for bad in [ids[:-1], [4, 5, 6, 7], [5, 5, 7, 8], ids.astype(float)]:
            with self.assertRaises(ValueError):
                permutation(bad, 4)
        with TemporaryDirectory() as d:
            file = Path(d)/"labels.gz"
            record = pack(ids, 8, file)
            self.assertEqual(unpack(record, file).tolist(), ids.tolist())
            with self.assertRaises(ValueError):
                unpack(dict(record, stride=1), file)
        epoch(.2, .2001)
        with self.assertRaises(ValueError):
            epoch(.2, .202)

    def test_grouping(self):
        rng = np.random.default_rng(42)
        coarse = np.zeros((8, 7))
        coarse[:, 0] = 8.
        coarse[:, 1:4] = np.indices((2,)*3).reshape(3, -1).T*25
        fine = np.repeat(coarse, 8, axis=0)
        fine[:, 0] /= 8
        fine[:, 1:4] += np.tile(np.indices((2,)*3).reshape(3, -1).T-.5, (8, 1))*2
        coarse[:, 1:4] = (coarse[:, 1:4]+.5*FB*25) % WIDTH
        fine[:, 1:4] = (fine[:, 1:4]+.5*FB*12.5) % WIDTH
        rows = rng.permutation(64)
        parent, errors = parents(coarse, fine[rows], 2)
        np.testing.assert_array_equal(parent, rows//8)
        self.assertLess(max(errors.values()), 1e-12)
        for bad in [np.roll(parent, 1), parent[:-1], np.zeros(64, dtype=int)]:
            with self.assertRaises(ValueError):
                validate_parent(bad, coarse, fine[rows], 2)
        coarse[0, 4] = .01
        with self.assertRaises(ValueError):
            validate_parent(parent, coarse, fine[rows], 2)

    def test_links(self):
        # A chain crossing x=0 at link five, with the right edge exactly on the cut.
        x = np.array([[49, 1, 1], [1, 1, 1], [6, 1, 1], [12, 1, 1], [1, 12, 1],
                      [1, 1, 12], [12, 12, 12], [24, 24, 24]], dtype=float)
        self.assertEqual(components(x, 2).tolist(), [0, 0, 0, 3, 4, 5, 6, 7])
        winner = descendant(np.array([0, 0, 0, 3]), 0, np.array([0, 1, 1, 1]))
        self.assertEqual((winner["leader"], winner["retained"], winner["second"]), (6, 2, 1))

    def test_majority(self):
        parent = np.repeat(np.arange(4), 8)
        c = np.array([0, 0, 2, 2])
        for amount, shared in [(8, 8), (9, 8), (9, 7)]:
            f = np.array([0]*amount+[amount]*(16-amount)+[0]*shared+[amount]*(16-shared))
            overlap = Overlap(c, f, parent)
            self.assertEqual(overlap.pair(0, 0)["reciprocal_majority"], amount > max(8, shared))
        # One-way majority. All 16 children of the first group in a 32-particle group.
        self.assertEqual(Overlap(c, np.zeros(32, dtype=int), parent).selection(1, 8)["pairs"], [])

    def test_floors(self):
        self.assertEqual(strict_floors(64, 8., 1.), (64, 512))
        self.assertEqual(strict_floors(64, 8., np.nextafter(1., 0.)), (64, 513))
        parent = np.repeat(np.arange(65), 8)
        c = np.array([0]*64+[64])
        f = np.array([0]*510+[510]*2+[0]*2+[510]*6)
        result = compare(parent, [c, f], [8., np.nextafter(1., 0.)])
        row = result[64]["nominal"]
        self.assertEqual(row["selection_matrix"], [[6, 2], [2, 510]])
        self.assertEqual(row["pairs"][0]["interlopers_from_below_cut"], 2)
        self.assertEqual(result[64]["strict_if_changed"]["eligible"], [1, 0])
        self.assertEqual(result[100]["nominal"]["eligible"], [0, 0])
