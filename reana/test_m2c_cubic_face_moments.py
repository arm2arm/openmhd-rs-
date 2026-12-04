"""Verify exact triangle moments for the optional cubic face reconstruction."""

import unittest

import numpy as np

from m2c_localized_refinement import third_polygon_moments


class CubicFaceMomentTests(unittest.TestCase):
    def test_triangle_fan_recovers_central_third_moments(self):
        corners = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]])
        d = (corners - corners.mean(axis=0))[None, :, :]
        e = np.roll(d, -1, axis=1)
        weights = np.cross(d, e)[:, :, 2] / 2
        actual = third_polygon_moments(d, e, weights, np.array([[0., 0., 1.]]))
        expected = np.array([[1., -.5, 0., -.5, 0., 0., 1., 0., 0., 0.]]) / 135
        np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-15)

    def test_polygon_out_of_its_bisector_is_rejected(self):
        d = np.array([[[1., 0., .1]]])
        e = np.array([[[0., 1., 0.]]])
        with self.assertRaisesRegex(ValueError, "polygon leaves its bisector"):
            third_polygon_moments(d, e, np.ones((1, 1)), np.array([[0., 0., 1.]]))
