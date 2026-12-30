"""Check the known-axis comparison independently on exact fractions."""
import unittest

from resolve import compare, previous


class Reader(unittest.TestCase):
    def setUp(self):
        def row(e, a):
            return dict(t=1/16, energy=e, axial=a)
        self.data = dict(drift=row(1., 0.), transverse=row(.75, .125),
                         projected=row(.875, .75), jump=row(.5, .5))
        self.printed = dict(energy=dict(estimate=.75, printed_interval=[.625, .875]),
                            axial=dict(estimate=.25, printed_interval=[.125, .375]))

    def test_scoring(self):
        data = compare(self.data, self.printed)
        self.assertEqual(data["improved_both"], ["transverse"])
        self.assertEqual(data["energy"]["inside"], ["transverse", "projected"])
        self.assertEqual(data["axial"]["inside"], ["transverse"])
        self.assertEqual(data["energy"]["interaction"], -.125)
        self.assertEqual(data["axial"]["interaction"], -.375)

    def test_archive(self):
        with self.assertRaisesRegex(ValueError, "wrong magnetic"):
            previous(b"{}")
        self.data["projected"]["t"] = 1.
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            compare(self.data, self.printed)
