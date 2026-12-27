"""Small signed spin and energy controls for the independent reader."""

import math
import unittest

from check_surface import ARMS, Cell, GUIDE, N, VOLUME, ZERO
from spin import compare, initial, seed


class Spin(unittest.TestCase):
    def test_signed_core_and_quiescent_boundary(self):
        for i, (x, y, z) in enumerate(ARMS):
            a, b = initial(i, 1), initial(i, -1)
            self.assertEqual(a, (b[0], -b[1], -b[2], 0., b[4]))
            if math.hypot(x, y, z) < 3 / 8:
                self.assertGreater(x * a[2] - y * a[1], 0)
                self.assertAlmostEqual(x * a[1] + y * a[2], 0.)
            else:
                self.assertEqual(a[1:4], ZERO)

    def test_thermal_closure_and_reversed_seed(self):
        i = 3 + N * (3 + N * 3)
        mass, px, py, pz, e = initial(i, 1)
        p = (e / VOLUME - GUIDE**2 / 2 - (px*px + py*py + pz*pz) / (2 * mass * VOLUME)) * (2/3)
        self.assertAlmostEqual(p, 0.1)
        cell = Cell(initial(i, 1), (0., 0., GUIDE), ZERO)
        seed(i, cell, 1)
        with self.assertRaises(ValueError):
            seed(i, cell, -1)
        with self.assertRaises(ValueError):
            seed(i, cell._replace(q=(*cell.q[:-1], e + 1e-8)), 1)

    def test_ratio_comparison(self):
        a = dict(mass_ratio=1.5, angular_ratio=0.25)
        b = dict(mass_ratio=1.5, angular_ratio=-0.25)
        self.assertEqual(compare(a, b), dict(mass_ratio=0., angular_ratio=0.5))


if __name__ == '__main__':
    unittest.main()
