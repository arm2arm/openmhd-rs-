"""Component separation on a smaller, different irregular mesh."""

import unittest
import numpy as np

from audit import BACKGROUND, DIVERGENCES, Operators, TOL, budget, split
from m2b_periodic_geometry import generators, irregular


class Components(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = Operators(irregular(4, generators(4, True)))
        cls.w = cls.ops.v / sum(cls.ops.v)
        cls.caps = dict.fromkeys(DIVERGENCES, 1.)

    def response(self, b):
        return self.ops.apply(b, self.ops.limiter(b))

    def test_constant(self):
        b = np.tile(BACKGROUND, (len(self.w), 1))
        p, z = split(b)
        np.testing.assert_array_equal(b, p)
        self.assertFalse(z.any())
        self.assertLess(float(np.max(abs(self.response(p)))), TOL)

    def test_fresh_limiters_and_changed_samples(self):
        b = np.sin(np.arange(len(self.w)*3).reshape(-1, 3)*.51) + BACKGROUND
        p, z = split(b)
        np.testing.assert_array_equal(p[:, :2], b[:, :2])
        full, xy, dz = map(self.response, (b, p, z))
        result = budget(self.w, full, xy, dz, self.caps)
        for k, name in enumerate(DIVERGENCES):
            self.assertAlmostEqual(result[name]["vertical_rms"]**2,
                                   np.average(dz[:, k]**2, weights=self.w))
        for j in range(3):
            damaged = dz.copy()
            damaged[0, j] += .01
            with self.assertRaises(ValueError):
                budget(self.w, full, xy, damaged, self.caps)
        b[0, 0] = np.nan
        with self.assertRaises(ValueError):
            split(b)


if __name__ == "__main__":
    unittest.main()
