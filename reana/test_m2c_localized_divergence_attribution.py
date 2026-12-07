"""Focused arithmetic checks for the matched divergence comparison."""

import unittest

import numpy as np

from m2c_localized_divergence_attribution import attribution


class LocalizedDivergenceAttributionTests(unittest.TestCase):
    def test_signed_cancellation_preserves_squared_rms_identity(self):
        volume = np.array([1., 3.])
        exact = np.array([2., -2. / 3.])
        error = -.75 * exact
        measured = attribution(volume, exact, exact + error, error)
        self.assertAlmostEqual(measured["fitted_rms"], .25 * measured["reference_rms"])
        self.assertAlmostEqual(measured["reconstruction_rms"], .75 * measured["reference_rms"])
        self.assertAlmostEqual(measured["twice_inner_product"], -2.)
        self.assertLess(measured["energy_balance"], 1e-14)

    def test_rejects_mismatched_decomposition(self):
        volume = np.ones(2)
        exact = np.array([2., -2.])
        with self.assertRaisesRegex(ValueError, "face-divergence linearity"):
            attribution(volume, exact, exact / 2., np.zeros(2))
