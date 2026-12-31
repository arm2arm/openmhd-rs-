import unittest

from material import flux, overlap, strips
from power import GUIDE


class Material(unittest.TestCase):
    def test_periodic_cover(self):
        self.assertAlmostEqual(overlap(0.9, 1.1, 0., 0.4), 0.2)
        self.assertAlmostEqual(overlap(0., 0.9, 2., 0.4), 0.3)
        self.assertAlmostEqual(overlap(-0.2, 0.1, 0.35, 0.5), 0.)

    def test_physical_area(self):
        cells = [dict(x=x, width=0.5, by=b) for x, b in [(0.25, 2.), (0.75, 4.)]]*9
        for a in (0.25, 0.8):
            self.assertAlmostEqual(flux(cells, 0.75, 1.125, a), 1.25)
        with self.assertRaises(ValueError):
            flux(cells[1:], 0.75, 1.125, 1.)

    def test_uniform_null(self):
        cells = [dict(x=x, width=0.5, by=GUIDE) for x in (0.25, 0.75)]*9
        self.assertAlmostEqual(strips(cells)["ratio"], 1., places=10)


if __name__ == "__main__":
    unittest.main()
