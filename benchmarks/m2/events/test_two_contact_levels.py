"""Failure controls for the two-contact area and convergence criteria."""
from fractions import Fraction as F
from pathlib import Path
import unittest

from check_two_contact_levels import check_sample, trends
from two_contacts import arguments, literal


class TwoContactLevels(unittest.TestCase):
    def test_tiny_area_presence_and_magnitude(self):
        tiny = F(1, 10**17)
        check_sample(tiny, tiny**2)
        check_sample(0, 0)
        for area, squared in ((tiny, 0), (0, tiny**2), (tiny * F(10001, 10000), tiny**2), (-tiny, tiny**2)):
            with self.subTest(area=area, squared=squared), self.assertRaises(ValueError):
                check_sample(area, squared)

    def test_both_channels_must_strictly_decrease(self):
        def pair(gas, low, high):
            return dict(state=dict(gas_l1=[gas, 0, 0, 0, 0], field_vector_l1=[low, high]))

        coarse = pair(3, 4, 5)
        self.assertTrue(trends([coarse, pair(2, 1, 2)])["decreasing"])
        for fine in (pair(3, 1, 2), pair(4, 1, 2), pair(1, 3, 4), pair(1, 4, 6)):
            self.assertFalse(trends([coarse, fine])["decreasing"])
        with self.assertRaises(ValueError):
            trends([coarse])

    def test_rust_material_sites_match_registered_arguments(self):
        sites = Path(__file__).resolve().parents[3] / "crates/mhd-vector-pot/tests/m2c_coupled/two-contact-sites.txt"
        self.assertEqual(sites.read_bytes(), arguments(literal())[-1].encode("ascii"))


if __name__ == "__main__":
    unittest.main()
