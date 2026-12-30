"""Independent small geometries for the archived-catalogue diagnostic."""
import struct
import unittest

from links import Cells, LENGTH, LINK, SEARCH, catalogue, measure


def line(*xs):
    return Cells({i: (x, 0., 0.) for i, x in enumerate(xs)}, LENGTH, SEARCH)


class Links(unittest.TestCase):
    def test_seam(self):
        row = measure(line(100 - LINK, 0.), {0}, {1})
        self.assertTrue(row["joined"])
        self.assertEqual(row["transition"]["margin"], 0.)
        self.assertEqual(row["cuts"][0]["ids"], [0, 1])

    def test_outsider(self):
        row = measure(line(0., .1875, .5), {0}, {2})
        self.assertEqual(row["transition"]["ids"], [1, 2])
        self.assertEqual([x["ids"] for x in row["cuts"]], [[0, 1], [1, 2]])
        self.assertIsNone(measure(line(0., 1.), {0}, {1})["transition"])

    def test_redundant(self):
        points = {0: (1., 1., 1.), 1: (1.25, .875, 1.),
                  2: (1.25, 1.125, 1.), 3: (1.5, 1., 1.)}
        row = measure(Cells(points, LENGTH, SEARCH), {0}, {3})
        self.assertTrue(row["joined"])
        self.assertEqual(row["transition"]["ties"], 4)
        self.assertEqual(row["cuts"], [])

    def test_majority(self):
        # ID 5 joins 0 and 1 before the two majorities connect.
        row = measure(line(0., .03125, .5, .53125, .5625, .25), {0, 1, 2}, {3, 4, 5})
        self.assertEqual(row["transition"]["distance"], .25)
        self.assertEqual(row["transition"]["ids"], [2, 5])

    def test_invalid(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            catalogue(2 * struct.pack("<Qddd", 1, 0., 0., 0.))
        with self.assertRaisesRegex(ValueError, "overlapping"):
            measure(line(0., .5), {0}, {0})
        with self.assertRaisesRegex(ValueError, "coarse"):
            measure(line(0., .25), {0}, {1}, coarse=True)
