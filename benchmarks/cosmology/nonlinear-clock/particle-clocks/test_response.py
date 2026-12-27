"""Small independent examples for the matched particle-clock diagnostics."""
import math
import unittest

import particle_response as p


def vector(x):
    return [(x, 0., 0.)]


class Sensitivity(unittest.TestCase):
    def test_periodic(self):
        self.assertEqual(p.subtract(vector(0.25), vector(99.75), True), (vector(0.5), 1))
        self.assertEqual(p.subtract(vector(0.25), vector(99.75), False), (vector(-99.5), 0))
        self.assertEqual(list(map(p.image, (50, -50, 1e-18))), [-50, -50, 1e-18])

    def test_rank(self):
        ids = list(range(10, 111))
        rows = vector(0)*98 + vector(5) + vector(-5) + vector(5)
        row, top = p.describe(ids, rows, 0)
        self.assertEqual(top, {108, 109})
        self.assertEqual(row["maximum_id"], 108)
        self.assertAlmostEqual(row["upper_share"], 2/3)
        self.assertAlmostEqual(row["rms"], math.sqrt(75/101))

    def test_linear_quantiles(self):
        row, _ = p.describe([2, 5], [(0., 0., 0.), (3., 4., 0.)], 0)
        self.assertEqual(row["median"], 2.5)
        self.assertEqual(row["p95"], 4.75)
        self.assertEqual(row["p99"], 4.95)

    def test_three(self):
        states = dict(coarse=vector(3), fine=vector(1), local=vector(4))
        value = p.analyze([8], states, False)
        self.assertEqual(value["cosine"], -1)
        self.assertEqual(value["shared_upper_ids"], 1)
        self.assertEqual(set(value["responses"]), {"pm", "local"})

    def test_interaction(self):
        states = dict(coarse=vector(99), fine=vector(2), local=vector(1), joint=vector(5))
        value = p.analyze([7], states, True)
        self.assertEqual(value["cosine"], 1)
        self.assertEqual(value["responses"]["interaction"]["rms"], 1)
        self.assertEqual(value["responses"]["pm"]["wrapped"], 1)
        self.assertEqual(value["responses"]["local_fine"]["wrapped"], 0)

    def test_degenerate(self):
        value = p.analyze([9], dict(coarse=vector(1), fine=vector(1), local=vector(4)), False)
        self.assertIsNone(value["cosine"])
        self.assertIsNone(value["shared_upper_ids"])
        self.assertIsNone(value["responses"]["pm"]["upper_share"])

    def test_invalid(self):
        states = dict(coarse=vector(1), fine=vector(1), local=vector(4))
        for change in (dict(mesh=vector(2)), dict(fine=[]), dict(local=vector(math.inf)),
                       dict(joint=[(1, 2)])):
            with self.assertRaises(ValueError):
                p.analyze([1], dict(states, **change), True)
        with self.assertRaises(ValueError):
            p.analyze([1, 1], {k: v*2 for k, v in states.items()}, False)


if __name__ == "__main__":
    unittest.main()
