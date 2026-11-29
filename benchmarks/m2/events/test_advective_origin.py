"""Independent literal controls for the S20 frame and mean-field replay."""
import unittest
from decimal import Decimal as D

from review_advective_origin import LIMITS, cross, deviations, moments, origins


ZERO = (D(0),) * 3
ONE = (D(1),) * 3


class AdvectiveOriginTests(unittest.TestCase):
    def test_volume_mean_uses_integrated_momentum_divided_by_mass(self):
        a = (D(1), D(4), (D(12), D(-4), D(8)), (D(2), D(-1), D(0)))
        b = (D(3), D(1), (D(-1), D(1), D(0)), (D(-2), D(3), D(4)))
        expected = ((D(0), D("0.5"), D("0.5")), (D(-1), D(2), D(3)))
        self.assertEqual(moments([a, b]), expected)
        self.assertEqual(moments([b, a]), expected)
        with self.assertRaisesRegex(ValueError, "positive cell volume and mass"):
            moments([a, (D(1), D(0), ZERO, ZERO)])

    def test_heun_origin_accumulates_the_previous_accepted_displacement(self):
        predictor, corrected = origins(ZERO, (D(2), D(-4), D(1)), (D(6), D(0), D(-1)), D("0.25"))
        self.assertEqual(predictor, (D("0.5"), D(-1), D("0.25")))
        self.assertEqual(corrected, (D(1), D("-0.5"), D(0)))
        next_p, next_h = origins(corrected, (D(8), D(2), D(0)), (D(4), D(-2), D(1)), D("0.5"))
        self.assertEqual(next_p, (D(5), D("0.5"), D(0)))
        self.assertEqual(next_h, (D(4), D("-0.5"), D("0.25")))

    def test_signed_periodic_winding_is_required_for_lifted_origin(self):
        position = (D("0.875"), D("0.25"), D("0.75"))
        lifted = (D("-0.125"), D("1.25"), D("0.75"))
        for winding, error in [((-1, 1, 0), D(0)), ((0, 0, 0), D(1))]:
            row = (winding, position, ZERO, ZERO)
            self.assertEqual(deviations(row, lifted, ZERO, ZERO, ZERO, ONE, ZERO, D(2))["origin"], error)
        with self.assertRaisesRegex(ValueError, "wrapped auxiliary origin"):
            deviations(((0, 0, 0), ONE, ZERO, ZERO), ONE, ZERO, ZERO, ZERO, ONE, ZERO, D(2))

    def test_nonparallel_frame_and_field_fix_the_sign_and_scale_of_the_gauge(self):
        velocity, mean = (D(2), D(0), D(-1)), (D(0), D(3), D(1))
        rate = cross(velocity, mean)
        self.assertEqual(rate, (D(3), D(-2), D(6)))
        offset = tuple(k / 8 for k in rate)
        reversed_row = ((0, 0, 0), ZERO, tuple(-k for k in offset), mean)
        errors = deviations(reversed_row, ZERO, offset, mean, mean, (D(2), D(1), D(1)), ZERO, D(3))
        self.assertEqual(errors["gauge_offset"], D("0.25"))
        self.assertGreater(errors["gauge_offset"], LIMITS["gauge_offset"])
        self.assertEqual(cross(velocity, velocity), ZERO)

    def test_mean_drift_and_an_inaccurate_report_are_measured_separately(self):
        drift = (D("1.000004"), D(1), D(1))
        for reported, measured, target_error, summary_error in [
            (drift, drift, D("2e-6"), D(0)),
            (ONE, drift, D("2e-6"), D("2e-6")),
            (drift, ONE, D(0), D("2e-6")),
        ]:
            row = ((0, 0, 0), ZERO, ZERO, reported)
            errors = deviations(row, ZERO, ZERO, measured, ONE, ONE, ZERO, D(2))
            self.assertEqual((errors["mean_field"], errors["reported_mean"]), (target_error, summary_error))
