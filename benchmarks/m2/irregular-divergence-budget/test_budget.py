"""Controls for signed RMS changes and the retained localized arrays."""

import json
from pathlib import Path
import unittest

import numpy as np

from budget import OPERATORS, TOL, audit, change, matching_volumes, project, report, response


class SignedChange(unittest.TestCase):
    def test_pure_gain_and_reversed_pattern(self):
        v = np.array([0.75, 0.25])
        a = np.array([1., -1.])
        coarse = response(v, a, -a/2, a)
        fine = response(v, a, 2*a, a)
        self.assertEqual(coarse["gain"], -0.5)
        self.assertEqual(coarse["interaction"], -3.)
        parts = change(coarse, fine)
        self.assertEqual(parts["resolved"], dict(analytic=0., gain=1.5, orthogonal=0.))
        self.assertEqual(parts["signed"], dict(analytic_power=0., error_power=-0.5, interaction=2.))

    def test_volume_weights_and_changing_grids(self):
        v = np.array([0.75, 0.25])
        a = np.array([1., -1.])
        b = np.array([1., 3.])
        self.assertEqual(project(v, a, b), (0., 3.))
        coarse = response(v, a, b, a)
        fine = response(np.repeat(v/2, 2), np.repeat(2*a, 2), np.repeat(b, 2), np.repeat(a, 2))
        parts = change(coarse, fine)
        self.assertEqual(parts["raw_change"], 0.)
        self.assertGreater(parts["signed"]["analytic_power"], 0.)
        self.assertLess(parts["signed"]["interaction"], 0.)
        self.assertEqual(fine["outside_arithmetic_rms"], np.sqrt(3.))

    def test_invalid_pair_and_flux(self):
        v = np.array([0.75, 0.25])
        with self.assertRaisesRegex(ValueError, "volume"):
            matching_volumes(v, v[::-1])
        q = np.tile([1., -3.], (3, 1)).T
        zero = dict.fromkeys(OPERATORS, 0.)
        audit(v, q, q[:, 1], zero)
        with self.assertRaisesRegex(ValueError, "arithmetic"):
            audit(v, q, -q[:, 1], zero)
        q[:, 2] += 1.
        with self.assertRaisesRegex(ValueError, "budget"):
            audit(v, q, q[:, 1], dict(zero, face_limited=1.))

    def test_archive(self):
        def compare(saved, current):
            if isinstance(saved, (int, float)):
                self.assertAlmostEqual(saved, current, delta=TOL)
            elif isinstance(saved, dict):
                self.assertEqual(saved.keys(), current.keys())
                for key in saved:
                    compare(saved[key], current[key])
            elif isinstance(saved, list):
                self.assertEqual(len(saved), len(current))
                for a, b in zip(saved, current):
                    compare(a, b)
            else:
                self.assertEqual(saved, current)

        compare(json.loads(Path(__file__).with_name("result.json").read_bytes()), report())


if __name__ == "__main__":
    unittest.main()
