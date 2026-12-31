"""Signed work and radius tests with exact synthetic pairs."""
import unittest

from crossed import bound, split


class Crossed(unittest.TestCase):
    def test_radius(self):
        for s in (-1., 1.):
            r = bound([(1., 2*s, s, s)], .875)
            self.assertTrue(r["achieved"])
            self.assertEqual((r["minimum"], r["factor"], r["capacity"]), (.25, 1.5, 1.5))
            self.assertEqual(r["centered_gap"], -.625)

    def test_interval(self):
        r = bound([(1., 2., 2., 1.), (1., 2., .5, 1.)], 2.5)
        self.assertEqual(r["reason"], "outside interval")
        self.assertGreater(r["margin"], 0.)
        self.assertGreater(r["violation"], .5)

    def test_missing(self):
        for d, reason in [(-1., "overshoot"), (1.5, "insufficient capacity"),
                          (2.1, "unsupported radius")]:
            self.assertEqual(bound([(1., 2., 1., 1.)], d)["reason"], reason)

    def test_coupling(self):
        effect = split(1., 3., 2., 7., 1.5, 7.)
        self.assertEqual([effect[k] for k in ("opening", "transport", "interaction", "excess")],
                         [3.5, 2.5, 3., -.5])
        with self.assertRaises(ValueError):
            split(1., 3., 2., 7., .5, 7.)
