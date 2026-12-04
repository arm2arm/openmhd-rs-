"""Check the signed response score on known nonuniform cell volumes."""

import unittest

import numpy as np

from m2c_localized_divergence_response import response


class LocalizedDivergenceResponseTests(unittest.TestCase):
    def test_signed_mode_requires_sensitivity_above_baseline(self):
        reference = np.array([3., 1., -2.])
        expected = np.array([1., -2., 3.])
        volume = np.array([1., 1., 2.])/4
        positive = response(reference, reference + expected, expected, volume)
        self.assertAlmostEqual(positive["gain"], 1.)
        self.assertAlmostEqual(positive["correlation"], 1.)
        self.assertTrue(positive["passed"])
        self.assertFalse(response(reference, reference - expected, expected, volume)["passed"])
        self.assertFalse(response(reference, reference, expected, volume)["passed"])
