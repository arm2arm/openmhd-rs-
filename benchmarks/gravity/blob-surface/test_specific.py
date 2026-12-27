"""Synthetic signed transfer identities for the fixed-volume reduction."""
import unittest

from specific import decompose, difference


def example(sign):
    def row(m, l):
        return dict(mass=m, conserved=[m], angular=[0., 0., l], lz=l, specific_lz=l/m)
    return dict(initial=row(2., sign*4.), final=row(4., sign*6.),
                face_torque=[0., 0., sign*4.], arm_torque=[0., 0., -sign*3.],
                body_torque=[0., 0., sign], surface=[2.], body=[0.],
                inward=[2., 1., 0.], outward=[0., 1., 0.])


class Specific(unittest.TestCase):
    def test_signed_growth_with_dilution(self):
        for sign in (-1, 1):
            result = decompose(example(sign))
            self.assertEqual(result["measured"], -0.25)
            self.assertEqual(result["terms"], dict(face=.5, arm=-.375, body=.125, mass=-.5))
            self.assertEqual(result["residual"], 0.)

    def test_two_changes(self):
        corrected = example(-1)
        corrected["face_torque"][2] -= 2.
        corrected["arm_torque"][2] += 2.
        delta = difference(decompose(corrected), decompose(example(1)))
        self.assertEqual(delta["measured"], 0.)
        self.assertEqual(delta["terms"], dict(face=.25, arm=-.25, body=0., mass=0.))

    def test_incomplete_budget(self):
        for field in ("face_torque", "arm_torque", "body_torque", "surface", "inward"):
            row = example(1)
            row[field][-1] += .5
            with self.assertRaises(ValueError):
                decompose(row)
        for field in ("mass", "specific_lz", "lz"):
            row = example(-1)
            row["initial"][field] = 0.
            with self.assertRaises(ValueError):
                decompose(row)


if __name__ == "__main__":
    unittest.main()
