"""Small REANA preflight checks for the independent §6.9 reduction."""

import io
import math
import unittest

import check


class TubeControl(unittest.TestCase):
    def test_orientation_periodicity_and_curl(self):
        p = (0.125, 0, 0.125)
        a, b = check.source(*p)
        self.assertAlmostEqual(math.dist(b, (0, check.FIELD, 0)), 0)
        self.assertAlmostEqual(math.hypot(*a), check.FIELD * (0.3 - 0.375 / math.sqrt(5)))
        self.assertEqual(check.source(1.125, 1, 2.125), (a, b))
        self.assertEqual(check.source(0, 0, 0.375), (a, b))
        self.assertEqual(check.source(0, 0.5, 0), ((0, 0, 0), (0, 0, 0)))

    def test_energy_and_parallel_leakage(self):
        # A purely axial unit field has mean |B_parallel| = 1.
        row = (0,) * 12 + (-1/math.sqrt(5), 0, 2/math.sqrt(5))
        result = check.magnetic([row], 4)
        self.assertAlmostEqual(result["energy_over_initial"], 0.25)
        self.assertAlmostEqual(result["mean_abs_axial_over_initial_rms"], 0.5)

    def test_periodic_endpoint_translation(self):
        wrapped = check.index(15, 15, 30)
        self.assertEqual(check.previous(0, "fixed"), wrapped)
        self.assertEqual(check.previous(0, "boost"), wrapped)
        self.assertEqual(check.previous(0, "comoving"), 0)
        self.assertEqual(check.previous(check.index(1, 1, 2), "fixed"), 0)

    def test_full_period(self):
        for motion in ("fixed", "comoving", "boost"):
            for i in range(check.COUNT):
                self.assertEqual(check.previous(i, motion, 1024), i)
        with self.assertRaises(ValueError):
            check.previous(0, "fixed", 1000)
        with self.assertRaises(ValueError):
            check.read_case(io.StringIO("INCLINED_TUBE_V1 fixed 16 64 0.0009765625\n"),
                            "fixed", crossing=True)

    def test_inverse_boost_on_conserved_integrals(self):
        # m=2, v=(1,1,2), internal plus magnetic energy=3.
        q = (0, 0, 0, 1, 2, 6, 0, 5, 18.25)
        self.assertEqual(check.undo_boost(q), (2, 2, 2, 4, 9))

    def test_reject_bad_streams(self):
        for line in ("", "C 1 4", "C 0 nan", "C 0 1 2"):
            with self.assertRaises(ValueError):
                check.record(io.StringIO(line), ["C", "0"], 1)
        with self.assertRaises(ValueError):
            check.read_case(io.StringIO("INCLINED_TUBE_V1 fixed 16 64 0.0009765625\n"), "seed")


if __name__ == "__main__":
    unittest.main()
