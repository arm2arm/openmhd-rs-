"""Small analytic controls for the archived expansion time decomposition."""

import math
import unittest

from check import components, relative_difference
from time_split import OMEGA, clock, decompose, heun, rotation


class TimeSplit(unittest.TestCase):
    def close(self, actual, expected):
        self.assertLess(abs(actual - expected), 1e-13)

    def test_eds_clock(self):
        duration, mid = clock(0.25, 1.)
        self.close(duration, 2.)
        self.close(mid, 4 / 9)
        self.close(clock(0.25, mid)[0], 1.)
        self.close(clock(mid, 1.)[0], 1.)
        for a, b in ((0., 1.), (1., 1.), (1., 0.25), (1., math.inf), (math.nan, 1.)):
            with self.assertRaises(ValueError):
                clock(a, b)

    def test_frozen_rotation(self):
        # Quarter turn at sqrt(a) = 1/2, Ω = π/2.
        a = 0.25
        q, f = rotation((2., 3.), a, 2.)
        self.close(q, -1.5)
        self.close(f, 4.)
        self.close(q**2 + a * f**2, 4 + a * 9)
        q, f = rotation((q, f), a, 2.)
        self.close(q, -2.)
        self.close(f, -3.)

    def test_heun_stages(self):
        a, dt = 0.375, 0.0625
        for q, f in ((1., 0.), (0., 1.), (0.375, -0.75)):
            # Apply explicit predictor and trapezoidal corrector in B*.
            root = math.sqrt(a)
            field = root * f
            h = root * OMEGA * dt
            predicted_q, predicted_field = q - h * field, field + h * q
            actual_q, actual_f = heun((q, f), a, dt)
            self.close(actual_q, q - h * (field + predicted_field) / 2)
            self.close(actual_f, (field + h * (q + predicted_q) / 2) / root)

    def test_mode_decomposition(self):
        # A quarter-wave component and constant offset survive cancellation
        # of the signed fundamental. Verify the residual with the full vectors.
        exact = [2., 0., -2., 0.]
        quarter = [0., 2., 0., -2.]
        measured = [x + 0.25 * y + 0.125 for x, y in zip(exact, quarter)]
        result = decompose(2., 2.25, 1.75, components(measured, exact, quarter),
                           relative_difference(measured, exact, exact))
        self.close(result["freeze"], 0.125)
        self.close(result["heun_increment"], -0.25)
        self.close(result["time"], -0.125)
        self.close(result["remaining"], 0.125)
        self.close(result["cancellation_ratio"], 0.)
        self.close(result["quadrature"], 0.25)
        self.close(result["outside"], 0.125 / math.sqrt(2))
        stepped = [x * 1.75 / 2 for x in exact]
        self.close(result["remaining_rms"], relative_difference(measured, stepped, exact))


if __name__ == "__main__":
    unittest.main()
