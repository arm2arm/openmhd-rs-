"""Independent ST1 preflight methods for separate REANA workflows."""

import math
import unittest

from check import G, potential
from transfer import checkpoint, commit, restore


class Transfers(unittest.TestCase):
    def setUp(self):
        self.state = dict(step=0, stars=[], history=[],
                          cells=[dict(id=i, m=1e35, x=[i, 0, 0]) for i in range(2)])
        self.rows = [dict(id=i, step=0, m=9e34, cold=1e34, heat=1e43, metals=1e32,
                          p=[0]*3, energy=1e43, dm=1e34, dz=1e31, du=1e42, v=[0]*3)
                     for i in range(2)]

    def test_batch_is_atomic(self):
        before = checkpoint(self.state)
        for last in (dict(self.rows[1], m=0), self.rows[0]):
            with self.assertRaises(ValueError):
                commit(self.state, [self.rows[0], last])
            self.assertEqual(checkpoint(self.state), before)
        with self.assertRaises(ValueError):
            commit(self.state, self.rows[:1])
        new = commit(self.state, self.rows)
        self.assertEqual(len(new["stars"]), 2)
        with self.assertRaises(ValueError):
            commit(new, self.rows)
        self.assertEqual(checkpoint(self.state), before)

    def test_restart_rejects_damage(self):
        blob = checkpoint(commit(self.state, self.rows))
        self.assertEqual(checkpoint(restore(blob)), blob)
        with self.assertRaisesRegex(ValueError, "checkpoint"):
            restore(blob.replace(b'"midpoint":1', b'"midpoint":2'))

    def test_jump_includes_new_pairs(self):
        # Both parents split. The interaction with the external mass cancels.
        point = lambda m, x: dict(m=m, x=[x, 0, 0])
        before = [point(10, 0), point(12, 3), point(5, 6)]
        after = [point(7, 0), point(8, 3), point(5, 6), point(3, 0), point(4, 3)]
        delta = potential(after, 4) - potential(before, 4)
        self.assertTrue(math.isclose(delta, -G*(3*7 + 4*8)/4, rel_tol=1e-14))
        self.assertEqual(potential(before[:1], 4), 0.)


if __name__ == "__main__":
    unittest.main()
