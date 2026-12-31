"""Small independent controls for scoring and rejecting altered inputs."""
import copy
import unittest

from analyze import compare


class Reader(unittest.TestCase):
    def setUp(self):
        def row(e, a):
            return dict(t=1/16, energy=e, axial=a)
        self.data = dict(drift=row(1., 0.), mean=row(.75, .125),
                         jump=row(.875, .125), both=row(.5, .5))
        self.printed = dict(energy=dict(estimate=.75, lower=.625, upper=.875),
                            axial=dict(estimate=.25, lower=.125, upper=.375))

    def test_scoring(self):
        result = compare(self.data, self.data["mean"], self.printed)
        self.assertEqual(result["improved_both"], ["mean", "jump"])
        self.assertEqual(result["axial"]["inside"], ["mean", "jump"])
        self.assertEqual(result["energy"]["inside"], ["mean", "jump"])
        self.assertEqual(result["energy"]["interaction"], -.125)
        self.assertEqual(result["axial"]["interaction"], .25)
        self.assertEqual(result["axial"]["both_minus_field"], .375)

    def test_damage(self):
        missing = dict(self.data)
        missing.pop("jump")
        wrong = copy.deepcopy(self.data)
        wrong["drift"]["t"] = .1
        invalid = copy.deepcopy(self.data)
        invalid["jump"]["energy"] = float("nan")
        for bad in (missing, wrong, invalid):
            with self.assertRaises(ValueError):
                compare(bad, self.data["mean"], self.printed)
        self.printed["axial"]["upper"] = .125
        with self.assertRaises(ValueError):
            compare(self.data, self.data["mean"], self.printed)
