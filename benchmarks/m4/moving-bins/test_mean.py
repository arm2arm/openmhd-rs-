"""Regression for fused binary64 accumulation in the irregular gas comparison."""
import unittest

import numpy as np

from review_irregular import _rounded_product_sum, volume_mean


class VolumeMean(unittest.TestCase):
    def test_round_once(self):
        step = 2.**-52
        self.assertEqual((1.+step)*(1.-step) - 1., 0.)
        self.assertEqual(_rounded_product_sum(1.+step, 1.-step, -1.), -step**2)
        weights = np.array([[.5, (1.+step)*.5]])
        field = np.array([[[-2., 2., 1.], [2.*(1.-step), -2.*(1.-step), 0.]]])
        np.testing.assert_array_equal(volume_mean(weights, field), [[-step**2, step**2, .5]])

    def test_constant_field_and_time_order(self):
        weights = np.array([[.25, .75], [.5, .5]])
        field = np.array([[[1., 2., 3.]]*2, [[1., 0., 0.], [0., 1., 0.]]])
        np.testing.assert_array_equal(volume_mean(weights, field), [[1., 2., 3.], [.5, .5, 0.]])

    def test_missing_weight(self):
        with self.assertRaises(ValueError):
            volume_mean([[.5]], [[[1., 0., 0.], [0., 1., 0.]]])


if __name__ == "__main__":
    unittest.main()
