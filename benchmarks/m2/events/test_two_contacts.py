"""Regression and adversarial controls for the separated moving-site fixture."""
from copy import deepcopy
from fractions import Fraction as F
import unittest

from two_contacts import arguments, key, literal, separate_paths
from s20_reference import oracle, two_contact_oracle, word


class TwoContactTests(unittest.TestCase):
    def test_inventory_and_no_legacy_admission(self):
        data = literal()
        fixed, paths = separate_paths(data)
        self.assertEqual(len(fixed), 126)
        self.assertEqual(set(paths), {key(data, j)[1] for j in range(2)})
        self.assertEqual(len(arguments(data)[-1].splitlines()), 129)
        with self.assertRaises(ValueError):
            oracle(data)

    def test_reject_second_moving_site_in_collision(self):
        data = literal()
        a, b = data["sites"][4], data["sites"][9]
        b["position"] = list(a["position"])
        b["position"][2] = word(F(3, 10))
        with self.assertRaises(ValueError):
            separate_paths(data)

    def test_perturbation_and_stationary_cover(self):
        original = literal()
        for case in ("missing", "extra", "cover", "winding"):
            with self.subTest(case=case), self.assertRaises(ValueError):
                data = deepcopy(original)
                sites = data["sites"]
                if case == "missing":
                    sites.pop()
                elif case == "extra":
                    sites[-1]["velocity"] = sites[4]["velocity"]
                elif case == "cover":
                    sites[11]["position"][0] = word(F(3, 32))
                else:
                    sites[-1]["winding"][0] = 1
                separate_paths(data)

    def test_competing_moving_site_excluded_from_both_triangles(self):
        data = literal()
        for i in range(2):
            rows = data["sites"]
            if i:
                rows = rows[5:10] + rows[:5] + rows[10:]
            changed = deepcopy(rows)
            changed[9]["position"] = [word(F(1+2*i, 4))]*3
            with self.assertRaisesRegex(ValueError, "competing generator"):
                two_contact_oracle(dict(data, sites=changed))


if __name__ == "__main__":
    unittest.main()
