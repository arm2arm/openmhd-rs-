import unittest

from kinematics import Cells, LENGTH, LINK, envelope, measure


class Kinematics(unittest.TestCase):
    def test_constant(self):
        self.assertEqual(envelope([0., .25, 0.], [0.] * 3), (.25**2, .25**2))

    def test_transverse(self):
        self.assertEqual(envelope([.125, .5, 0.], [.25, 0., 0.]), (.5**2, .375**2 + .5**2))

    def test_clipped(self):
        for speed in (.125, -.125):
            self.assertEqual(envelope([.25, 0., 0.], [speed, 0., 0.]), (.125**2, .375**2))

    def test_chain(self):
        # The middle particle can reach either endpoint but cannot touch both at once.
        cells = Cells({i: (.375*i, 0., 0.) for i in range(3)}, LENGTH, LINK + .25)
        drift = {0: (0.,) * 3, 1: (.125, 0., 0.), 2: (0.,) * 3}
        row = measure(cells, drift, {0}, {2})
        self.assertTrue(row["possible"]["joined"])
        self.assertFalse(row["now"]["joined"])
        self.assertFalse(row["persistent"]["joined"])
