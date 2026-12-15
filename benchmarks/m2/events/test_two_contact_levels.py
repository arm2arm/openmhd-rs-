"""Failure controls for the two-contact area and convergence criteria."""
from fractions import Fraction as F
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from check_two_contact_clock import review
from check_two_contact_levels import check_sample, trends
from two_contacts import arguments, literal, reference
from s20_reference import encode


class TwoContactLevels(unittest.TestCase):
    def test_registered_clock_and_rejection_controls(self):
        archive = Path(__file__).resolve().parents[3] / "tests/reference/m2c_oblique_wave/two-contact-clock-20261215"
        binary = "ac89908c09c46219dace55cd4e45be706a77e73b483f1c10cd28908fed697f85"
        params = ["--two-contacts", "--certify-event-windows", "120000", "100000", "50000000", "128"]
        with TemporaryDirectory() as work:
            folder = Path(work)
            (folder/"reference").mkdir()
            (folder/"native.json").write_bytes((archive/"native.json").read_bytes())
            (folder/"clock.raw").write_bytes(gzip.decompress((archive/"clock.raw.gz").read_bytes()))
            data = literal()
            for name, result in (("literal", data), ("arguments", arguments(data)), ("reference", reference(data))):
                (folder/"reference"/(name+".json")).write_bytes(encode(result))
            result = review(folder, binary, params, test=True)
        self.assertEqual(encode(result), (archive/"review.json").read_bytes())
        self.assertEqual(result["target_ticks"], [349525, 350549])
        self.assertEqual(result["rounded_witnesses"], 1066)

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
