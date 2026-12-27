"""Analytic controls for the published conventions. No archive or solver needed."""

import math
import unittest

from compare import dust_model, gas_means


class Reduction(unittest.TestCase):
    def test_average(self):
        # Endpoint weights 1:2:1, instantaneous stress/pressure 0,1,1.
        rows = [dict(mass=1, sound=1, pressure=1, reynolds=0, gravity=0),
                dict(mass=2, sound=4, pressure=2, reynolds=1, gravity=1),
                dict(mass=4, sound=4, pressure=4, reynolds=2, gravity=2)]
        values = gas_means(rows)
        self.assertAlmostEqual(values["mean_Q"], 1.5 * math.sqrt(5 / 3))
        self.assertAlmostEqual(values["mean_alpha_2017"], 0.3)
        self.assertAlmostEqual(values["stress_over_pressure"], 8 / 9)
        self.assertAlmostEqual(values["alpha_2017_from_means"], 0.4 * 8 / 9)
        self.assertAlmostEqual(values["gravity_share"], 0.5)

    def test_dust_model(self):
        # At St = 0.013 the adopted St and diffusivity cancel in code units.
        self.assertAlmostEqual(dust_model(0.013), 1 / math.sqrt(1.9488336))
        self.assertIsNone(dust_model(0.001))
        self.assertIsNone(dust_model(0.85))


if __name__ == "__main__":
    unittest.main()
