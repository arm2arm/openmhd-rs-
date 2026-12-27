"""Synthetic controls for the fixed-length force comparison. Requires only NumPy."""
import unittest

import numpy as np

import reduce_physical as p


class Physical(unittest.TestCase):
    def test_phase_decomposition(self):
        ref = np.array([[3., 4., 0.], [0., 0., 5.]])
        origin = ref + [1., -2., 0.]
        half = ref + [1., 2., 0.]
        result = p.decompose(origin, half, ref)
        self.assertEqual(result["reference_rms"], 5.)
        self.assertAlmostEqual(result["mean_relative_rms"], 0.2)
        self.assertAlmostEqual(result["half_difference_relative_rms"], 0.4)
        self.assertEqual(result, p.decompose(half, origin, ref))
        # The two pieces partition mean squared error, including a zero mean error.
        pair = p.decompose(ref-3., ref+3., ref)
        self.assertEqual(pair["mean_error_rms"], 0.)
        self.assertAlmostEqual(pair["half_difference_rms"]**2, 27.)
        for bad in (ref[:-1], np.zeros_like(ref), np.full_like(ref, np.nan)):
            with self.assertRaises(ValueError):
                p.decompose(origin, half, bad)

    def test_strict_trend_and_retained_failure(self):
        reference = {}
        for phase, values in [("origin", (0.08, 0.04, 0.03)), ("half", (0.02, 0.02, 0.025))]:
            for side, v in zip(p.SIDES, values):
                for alpha in p.SPLITS:
                    reference[f"{side}-{phase}-a{alpha}"] = dict(relative_rms=v, passed=v <= 0.05)
        trend = p.trends(reference)
        self.assertTrue(trend["origin-a4"]["strictly_decreasing"])
        self.assertEqual(trend["half-a6"]["successive_decreases"], [False, False])
        item = dict(reference=reference, ewald=dict(passed=True), refinement=trend)
        data = dict(cohorts={"dense": item}, translations={"256-half": dict(passed=False)},
                    grids={"128-512": dict(passed=False)})
        self.assertCountEqual(p.failures(data), ["dense/128-origin-a4", "dense/128-origin-a6",
                                                 "translations/256-half", "grids/128-512"])
        item.update(ewald=dict(passed=False), reference={})
        self.assertIn("dense/ewald", p.failures(data))

    def test_native_inventory_and_shift(self):
        catalogue = (np.array([5, 8]), np.array([3., 2.]),
                     np.array([[1.875, 0., 0.125], [0.25, 0.25, 1.875]]))
        raw = (b"id,mass,x,y,z,gx,gy,gz\n"
               b"5,3,0.125,0.25,0.375,-2,3,4\n"
               b"8,2,0.5,0.5,0.125,6,0,-1\n")

        def table(body):
            return p.native_table(body, catalogue, [0.5]*3, 4, 2.)

        np.testing.assert_array_equal(table(raw), [[-2, 3, 4], [6, 0, -1]])
        for old, new in [(b"5,3,", b"8,3,"), (b"8,2,", b"8,1,"), (b"0.375", b"0.374"),
                         (b"0.125", b"2.125"), (b"-2", b"inf"), (b"id,mass", b"mass,id")]:
            with self.assertRaises(ValueError):
                table(raw.replace(old, new, 1))
        with self.assertRaises(ValueError):
            table(raw[:-1])

    def test_common_digest_and_signed_samples(self):
        values = {k: np.array([[1., 2., -3.]]) for k in p.COUNTS}
        saved = {k: v.tolist() for k, v in values.items()}
        key, digest = "128-whole", "f"*64
        p.common(key, digest, digest, values, saved)
        with self.assertRaises(ValueError):
            p.common(key, digest, "e"*64, values, saved)
        for group in p.COUNTS:
            with self.assertRaises(ValueError):
                p.common(key, digest, digest, values, {**saved, group: -values[group]})
        with self.assertRaises(ValueError):
            p.common(key, digest, digest, values, {})


if __name__ == "__main__":
    unittest.main()
