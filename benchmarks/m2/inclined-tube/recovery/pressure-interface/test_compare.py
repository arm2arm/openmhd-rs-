"""Reference-window controls for REANA."""
import unittest

from compare import RULES, matched, scoring, separation, statistics


class Check(unittest.TestCase):
    def test_alignment(self):
        fine = matched(dict(curve=[[i, 1] for i in range(129)]), 32)
        coarse = matched(dict(curve=[[i, 2] for i in range(65)]), 16)
        energy = separation(coarse, fine, "energy")
        self.assertEqual(energy["delta"], list(range(65)))
        self.assertEqual(energy["positive_visible"], 64)
        self.assertIsNone(energy["first_negative"])
        coarse[0][0] = 1e-14
        delta = separation(coarse, fine, "energy")
        self.assertEqual(delta["delta"][0], -1e-14)
        self.assertIsNone(delta["first_negative"])
        coarse[1][0] = 3
        self.assertEqual(separation(coarse, fine, "energy")["first_negative"], 1)
        with self.assertRaises(ValueError):
            matched(dict(curve=fine), 32)

    def test_stroke(self):
        scores, _, _ = statistics([0., 1., 2.], [[1., 0., 1.]]*3)
        self.assertEqual(scores["inside"], 2)
        self.assertEqual(scores["signed"], 0.)
        paper = dict(energy=[[1., 1., 1.]]*65, axial=[None]*32+[[1., 1., 1.]]*33)
        curves = {k: [[1., 1.] for _ in range(65)] for k in RULES}
        curves["interface"][31] = [0., 0.]
        curves["interface"][32] = [1., 0.]
        curves["interface"][64] = [0., 1.]
        scores = scoring(curves, paper)
        self.assertEqual(scores["interface"]["both"], 31)
        self.assertEqual(scores["interface"]["both_ticks"], list(range(33, 64)))
        self.assertEqual(scores["pressure"]["interface_worse_ticks"],
                         dict(energy=[31, 64], axial=[32]))
        with self.assertRaises(ValueError):
            statistics([0.], [[0., 1., 2.]])
