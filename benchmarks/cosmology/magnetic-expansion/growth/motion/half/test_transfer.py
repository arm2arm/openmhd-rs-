"""Controls for the spline comparison, with no simulation inputs."""
import unittest
from transfer import growth, reference, softening


class Transfer(unittest.TestCase):
    def test_unsoftened(self):
        for guide in (0., growth.GUIDE):
            row = reference(guide, 0.)
            original = growth.reference(guide, 32)[0][-1]
            self.assertEqual(row["weight"], 1.)
            self.assertLess(max(abs(row[k]-original[i]) for k, i in (("gas", 0), ("dm", 2))), 1.e-12)

    def test_both_fields(self):
        self.assertEqual(softening.moment(0), 1)
        for guide in (0., growth.GUIDE):
            a, b, exact = [reference(guide, eps) for eps in (1/16, 1/32, 0.)]
            for k in ("gas", "dm", "weight"):
                self.assertLess(a[k], b[k])
                self.assertLess(b[k], exact[k])


if __name__ == "__main__":
    unittest.main()
