"""Check the per-cell normalization of a matched divergence difference."""

import unittest

import numpy as np

from m2c_localized_divergence_residuals import paired


class LocalizedDivergenceResidualTests(unittest.TestCase):
    def test_scales_the_difference_with_actual_per_cell_volumes(self):
        volume = np.array([.125, .875])
        analytic = np.array([[2., 1., 1.], [1., -2., 1.]])
        fitted = analytic + np.array([[2., 0., 0.], [0., 0., 0.]])
        observed = paired(fitted,analytic,volume,2.)
        self.assertAlmostEqual(observed["cell_ls"]["delta"], 2*np.sqrt(volume[0]))
        self.assertAlmostEqual(observed["cell_ls"]["scaled_delta"], .5*np.sqrt(volume[0]))
        self.assertEqual(observed["face_limited"]["delta"], 0.)
        self.assertEqual(observed["face_mean"]["scaled_delta"], 0.)
