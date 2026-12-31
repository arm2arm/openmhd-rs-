"""REANA synthetic controls, one method per workflow."""
import unittest

from ledger import audit, independent, octant, partition, pin


def measure(left, right):
    ids = list(range(1, len(left)+1))
    points = [(1., 2., 3.)]*len(ids)
    return audit(ids, left, right, *(partition(ids, points, k) for k in (left, right)))


class Ledger(unittest.TestCase):
    def test_periodic_chain(self):
        points = [(0.01, 0., 0.), (0.32, 0., 0.), (99.71, 0., 0.), (50., 50., 50.),
                  (50.3125, 50., 50.), (50.2, 50.3, 50.3)]
        self.assertEqual(independent(points), [0, 0, 0, 3, 3, 5])
        with self.assertRaises(ValueError):
            independent([(100., 0., 0.)])

    def test_crossings(self):
        a = [0]*255 + [1]*512
        b = [0]*256 + [1]*511
        row = measure(a, b)["bins"]["256"]
        self.assertEqual(row["change"], 2)
        self.assertEqual(row["crossings"]["256"]["up"], [1])
        self.assertEqual(row["crossings"]["512"]["down"], [256])
        self.assertEqual(measure(b, a)["bins"]["256"]["change"], -2)
        self.assertEqual(row["spatial_se"], 2.)

    def test_double_jump(self):
        row = measure([0]*255 + list(range(1, 258)), [0]*512)["bins"]["256"]
        self.assertEqual(row["change"], 0)
        self.assertEqual([x["up"] for x in row["crossings"].values()], [[1], [1]])

    def test_split_merge_unpaired(self):
        a, b = [0]*512, [0]*256 + [1]*256
        split = measure(a, b)
        self.assertEqual((split["splits"], split["mergers"]), ([1], []))
        self.assertEqual(split["bins"]["256"]["unpaired"], [[], [257]])
        self.assertEqual(split["left"][0]["ties"], 2)
        self.assertEqual(split["left"][0]["best_leader"], 1)
        merge = measure(b, a)
        self.assertEqual(merge["mergers"], [1])
        self.assertEqual(merge["bins"]["256"]["change"], -2)

    def test_exact_half(self):
        row = measure([0]*256 + [1]*256, [0, 1]*256)
        self.assertEqual(row["splits"] + row["mergers"], [])
        self.assertEqual(row["bins"]["256"]["unpaired"], [[257], [2]])

    def test_spatial(self):
        self.assertEqual(octant([(99., 49., 49.), (0., 51., 49.)]), 3)
        row = measure([0]*256, list(range(256)))
        self.assertEqual(row["bins"]["256"]["spatial_se"], 1.)
        self.assertEqual(row["bins"]["256"]["unpaired"], [[1], []])
        self.assertEqual(row["left"][0]["underflow_particles"], 256)

    def test_identity(self):
        p = [(0., 0., 0.)]*3
        for ids in ([1, 1, 3], [3, 2, 1], [1, 2]):
            with self.assertRaises(ValueError):
                partition(ids, p, [0, 1, 0])
        key = lambda a: pin(partition([1, 2, 3], p, a))
        self.assertEqual(key([0, 1, 0]), key([1, 2, 1]))
        self.assertNotEqual(key([0, 1, 0]), key([0, 1, 1]))


if __name__ == "__main__":
    unittest.main()
