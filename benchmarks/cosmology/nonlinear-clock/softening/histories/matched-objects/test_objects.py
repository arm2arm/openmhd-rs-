import unittest

from haloes import Partition, balance, centre
from spatial import Cells


class Objects(unittest.TestCase):
    def test_ties(self):
        ids = [8, 24, 33, 54, 70]
        a = Partition(ids, [2, 2, 2, 2, 3])
        b = Partition(ids, [9, 3, 3, 9, 3])
        row = a.match(8, b)
        self.assertEqual((row["leader"], row["ties"], row["shared"]), (8, 2, 2))
        self.assertTrue(row["reciprocal"])
        self.assertEqual(row["jaccard"], .5)

    def test_reverse(self):
        ids = [7, 9, 13, 14, 21, 33]
        a = Partition(ids, [7, 7, 6, 6, 6, 6])
        b = Partition(ids, [3, 3, 3, 3, 3, 5])
        self.assertEqual(a.match(7, b)["reverse"], 13)
        self.assertFalse(a.match(7, b)["reciprocal"])
        self.assertTrue(a.match(13, b)["reciprocal"])

    def test_ids(self):
        with self.assertRaises(ValueError):
            Partition([5, 5], [1, 2])
        with self.assertRaises(ValueError):
            Partition([1, 5], [3, 7]).match(1, Partition([1, 6], [3, 7]))

    def test_periodic(self):
        points = {7: (9.5, 0., 4.), 11: (.5, 9., 7.), 15: (9., 1., 5.)}
        cells = Cells(points, 10., 1.2)
        for ids, expected in [([7, 11], [0., 9.5, 5.5]), ([7, 11, 15], [9.5, 0., 5.])]:
            self.assertEqual(centre([points[i] for i in ids], 10.)[0], expected)
            self.assertEqual(cells.centre(ids), expected)
        with self.assertRaises(ValueError):
            centre([(10., 5., 6.)], 10.)

    def test_aperture(self):
        positions = [0., 1., 2., 2.0001, 9., 10., 10.1]
        cells = Cells({i: (x, 0., 0.) for i, x in enumerate(positions)}, 11., 2.)
        small, large = cells.inside((0., 0., 0.))
        self.assertEqual(sorted(small), [0, 1, 5, 6])
        self.assertEqual(sorted(large), [0, 1, 2, 4, 5, 6])

    def test_balance(self):
        row = balance([3, 5, 7], [5, 6, 13, 14], [3, 5, 6, 13], [3, 6, 14])
        self.assertEqual(row, dict(gained=3, lost=2, gained_inside=2, lost_inside=1))
