"""Portable replay controls with synthetic ledgers. No archive is required."""

import math
import unittest

import check_common as c
import refinement as r


# This density puts the binary64 power very close to a rounding midpoint
# (Drift, side 64, clock 1536, step 7, plane 61). The synthetic four-plane
# problem below uses precisely the same density with a smaller heat deficit.
DENSITY = 64 * 1.84164512014226407e-4
LOW = float.fromhex("0x1.400be92ee1670p-11")
HIGH = math.nextafter(LOW, math.inf)


def thresholds(n):
    k0 = 2.72079200105831542e-3
    return tuple(k0 * p / ((c.GAMMA-1)*n) for p in (LOW, HIGH))


def sample():
    """Choose the other valid bound to exercise the opt-in path on either libm."""
    m = DENSITY/4
    low, high = thresholds(4)
    floor = high if c.bound(m, 4) == low else low
    heat = math.nextafter(low, 0.)
    speed = 2.**-18
    before = [(m, m*q, 0., 0., (heat if i == 0 else high+1e-7) + m*q*q/2)
              for i, q in enumerate((0., speed, 0., -speed))]
    scale, planes, faces = c.project(before, "scaled", bounds=[floor]*4)
    after = []
    for i, (_, j, y, z, energy) in enumerate(before):
        left, right = faces[i-1], faces[i]
        after.append((m, j+(left[2]-right[2]), y, z, energy+(left[3]-right[3])))
    return dict(SCALE=scale, BEFORE=before, PLANE=planes, RIGHT=faces, AFTER=after)


class Portable(unittest.TestCase):
    def test_brackets(self):
        self.assertEqual(r.portable_k0(), 2.72079200105831542e-3)
        self.assertEqual(r.power_bracket(DENSITY, c.GAMMA), (LOW, HIGH))
        # Here the nearest value is the upper neighbor.
        upper = float.fromhex("0x1.6a09e667f3bcdp+0")
        self.assertEqual(r.power_bracket(2., 0.5), (upper, math.nextafter(upper, 0.)))
        self.assertEqual(r.power_bracket(1., c.GAMMA), (1.,))
        for value in (0., -1., math.inf, math.nan):
            with self.assertRaises(ValueError):
                r.power_bracket(value, c.GAMMA)

    def test_bounds(self):
        n = 64
        low, high = thresholds(n)
        self.assertEqual(high, 3.89269007831188616e-8)
        self.assertEqual(low, math.nextafter(high, 0.))
        heat = 3.89268804118037913e-8
        before = [(DENSITY/n, 0., 0., 0., heat)] * n

        def verify(floor):
            planes = [(floor, heat, floor-heat)] * n
            return r.verified_bounds(before, planes)

        for floor in (low, high):
            self.assertEqual(verify(floor), [floor]*n)
        # Both are within the original coefficient tolerance, but neither
        # can be obtained by rounding the power and then scaling it.
        for floor in (math.nextafter(low, 0.), math.nextafter(high, math.inf)):
            with self.assertRaisesRegex(ValueError, "outside power bracket"):
                verify(floor)
        with self.assertRaisesRegex(ValueError, "heat coefficients"):
            verify(high+1e-12)

    def test_exchange(self):
        step = sample()
        first = step["PLANE"][0]
        self.assertAlmostEqual(first[9], 0.5, places=14)  # equal jumps, zero net impulse
        self.assertEqual(first[4], 4*first[2]/((DENSITY/4)*2.**-36))
        result = c.exchange(step, "scaled", verify_bounds=r.verified_bounds)
        self.assertAlmostEqual(result["scale"], 0.5, places=14)
        self.assertEqual(result["required_heat"], first[2])
        # The other deficit changes both the ratio and the mixing load.
        # The strict reader must still reject the alternate ledger.
        _, strict, _ = c.project(step["BEFORE"], "scaled")
        self.assertGreater(abs(strict[0][4]-first[4]), 1e-10)
        with self.assertRaises(ValueError):
            c.exchange(step, "scaled")

    def test_rejections(self):
        for tag, k in (("PLANE", 1), ("PLANE", 2), ("PLANE", 4), ("PLANE", 9),
                       ("RIGHT", 1), ("RIGHT", 2), ("RIGHT", 3), ("AFTER", 1), ("AFTER", 4)):
            with self.subTest(tag=tag, component=k):
                step = sample()
                row = list(step[tag][0])
                if tag == "PLANE" and k in (1, 2):
                    row[k] = math.nextafter(row[k], math.inf)
                else:
                    row[k] += 2e-10
                step[tag][0] = tuple(row)
                with self.assertRaises(ValueError):
                    c.exchange(step, "scaled", verify_bounds=r.verified_bounds)
        step = sample()
        step["SCALE"] = (0.5, 1.)
        with self.assertRaisesRegex(ValueError, "common scale"):
            c.exchange(step, "scaled", verify_bounds=r.verified_bounds)


if __name__ == "__main__":
    unittest.main()
