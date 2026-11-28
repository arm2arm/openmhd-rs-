"""Analytic controls for the physical exchange occurring inside a transient contact."""

import unittest
from fractions import Fraction as F

from clip_exchange_window import Window, error_bounds, integrate


class ContactWindowTests(unittest.TestCase):
    def test_signed_reversal_is_split_at_the_zero(self):
        self.assertEqual(integrate(-1, 3, 1), (1, F(5, 4)))
        self.assertEqual(integrate(-1, 3, 1, F(1, 8), F(3, 8)), (0, F(1, 16)))
        self.assertEqual(integrate(1, -3, 1, F(1, 8), F(3, 8)), (0, F(1, 16)))

    def test_linear_face_taper_outside_the_true_contact_is_measured(self):
        window = Window((F(3, 8),) * 2, (F(5, 8),) * 2)
        window.advance(0, F(1, 2), F(1, 2), 0, 4)
        window.advance(F(1, 2), 1, F(1, 2), 4, 0)
        result = window.result()
        self.assertEqual(result["physical_full_absolute"], 2)
        self.assertEqual(result["inside_absolute"], (F(7, 8), F(7, 8)))
        self.assertEqual(result["outside_absolute"], (F(9, 8), F(9, 8)))
        self.assertEqual(result["inside_signed"], result["inside_absolute"])

    def test_opposite_root_strips_bound_all_four_event_endpoint_combinations(self):
        w = Window((0, F(1, 4)), (F(3, 4), 1))
        w.advance(0, 1, 1, -2, 2)
        r = w.result()
        self.assertEqual(r["inside_signed"], (-F(3, 8), F(3, 8)))
        self.assertEqual(r["inside_absolute"], (F(1, 4), 1))
        for birth in (F(0), F(1, 4)):
            for death in (F(3, 4), F(1)):
                signed, absolute = integrate(-2, 2, 1, birth, death)
                self.assertLessEqual(r["inside_signed"][0], signed)
                self.assertLessEqual(signed, r["inside_signed"][1])
                self.assertLessEqual(r["inside_absolute"][0], absolute)
                self.assertLessEqual(absolute, r["inside_absolute"][1])

    def test_native_clock_weight_and_elapsed_time_are_accounted_for_separately(self):
        w = Window((F(1, 4),) * 2, (F(3, 4),) * 2)
        h = F(1) - F(1, 1 << 53)
        w.advance(0, 1, h, 4, 4)
        r = w.result()
        self.assertEqual(r["physical_full_signed"], 4)
        self.assertEqual(r["native_full_signed"], 4 * h)
        self.assertEqual(r["inside_signed"], (2, 2))
        self.assertEqual(r["rounding_upper"], F(1, 1 << 51))

    def test_reference_uncertainty_is_retained_for_a_signed_channel(self):
        result = error_bounds((-F(3, 2), -F(1, 2)), (-F(4, 5), -F(3, 5)), F(2))
        self.assertEqual(
            result, {"difference": ["-9/10", "3/10"], "relative_error_upper": "9/20"}
        )
        with self.assertRaisesRegex(ValueError, "positive normalization"):
            error_bounds((0, 0), (-1, 1), 0)
