"""Independent rational controls for the S20 surface-moment diagnostic."""

import unittest
from fractions import Fraction as F

from review_event_stage import (
    archived_triangle_moments,
    covariance_checks,
    triangle_moments,
)


class EventStageMomentTests(unittest.TestCase):
    def test_tilted_triangle_has_exact_surface_average_covariance(self):
        vertices = [(0, 0, 0), (2, 0, 2), (0, 1, 0)]
        expected = (
            (F(2, 9), F(-1, 18), F(2, 9)),
            (F(-1, 18), F(1, 18), F(-1, 18)),
            (F(2, 9), F(-1, 18), F(2, 9)),
        )
        for ordered in (vertices, vertices[::-1]):
            center, cov = triangle_moments(ordered)
            self.assertEqual(center, (F(2, 3), F(1, 3), F(2, 3)))
            self.assertEqual(cov, expected)

    def test_tiny_translated_triangle_retains_squared_length_scaling(self):
        origin = (F(17, 64), F(19, 64), F(13, 64))
        h = F(1, 1 << 68)
        edges = [(0, 0, 0), (2, 0, 2), (0, 1, 0)]
        vertices = [tuple(a + h * b for a, b in zip(origin, p)) for p in edges]
        center, cov = triangle_moments(vertices)
        unit, expected = triangle_moments(edges)
        self.assertEqual(center, tuple(a + h * b for a, b in zip(origin, unit)))
        self.assertEqual(cov, tuple(tuple(h * h * t for t in row) for row in expected))
        self.assertEqual(covariance_checks(cov, (-0.5, 0, 0.5))["failed"], [])

    def test_rounded_vertices_lose_a_positive_sub_ulp_triangle(self):
        h = F(1, 1 << 68)
        vertices = [
            (F(1) + a * h, F(1) + b * h, F(1)) for a, b in [(0, 0), (1, 0), (0, 1)]
        ]
        _, exact = triangle_moments(vertices)
        _, rounded = archived_triangle_moments(vertices, h * h / 2)
        self.assertGreater(exact[0][0], 0)
        self.assertEqual(covariance_checks(exact, (0, 0, 1))["failed"], [])
        self.assertEqual(
            covariance_checks(rounded, (0, 0, 1))["failed"], ["zero scale"]
        )

    def test_scaled_tangency_guard_straddles_original_threshold(self):
        for scale in (1, F(1, 1 << 100)):
            for ratio, expected in ((F(9, 10**10), []), (F(11, 10**10), ["normal"])):
                c = ((scale, 0, 0), (0, scale, 0), (0, 0, scale * ratio))
                self.assertEqual(covariance_checks(c, (0, 0, 1))["failed"], expected)

    def test_psd_and_symmetry_guards_report_separate_components(self):
        shape = ((1, F(1, 4), 0), (F(1, 4), 1, 0), (0, 0, 0))
        self.assertEqual(covariance_checks(shape, (0, 0, 1))["failed"], [])
        skew = ((1, F(1, 8), 0), (F(1, 4), 1, 0), (0, 0, 0))
        self.assertEqual(covariance_checks(skew, (0, 0, 1))["failed"], ["symmetry"])
        indefinite = ((1, 2, 0), (2, 1, 0), (0, 0, 0))
        self.assertEqual(covariance_checks(indefinite, (0, 0, 1))["failed"], ["minor"])
        negative = ((-1, 0, 0), (0, 1, 0), (0, 0, 0))
        self.assertEqual(
            covariance_checks(negative, (0, 0, 1))["failed"], ["diagonal", "minor"]
        )
