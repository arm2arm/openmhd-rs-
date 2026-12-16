"""Exercise physical replay and reject aliased trajectories and clocks."""
from copy import deepcopy
import lzma
import unittest

import numpy as np

from paths import CLOCKS, GROUPS, PREVIOUS, Motion, compare_group, measure, previous, velocity


class PlaneTiming(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group = "fluid-spectral-g8p16"
        cls.trace = lzma.decompress((PREVIOUS / (cls.group + ".txt.xz")).read_bytes())

    def test_inventory(self):
        for group in GROUPS:
            b, d, c = [Motion(group, label) for label in "BDC"]
            self.assertEqual([x.dt for x in (b, d, c)], [1/512]*3)
            self.assertEqual([x.windows for x in (b, d, c)], [1, 2, 2])
            self.assertEqual([x.paths for x in (b, d, c)], [1, 1, 2])
            self.assertEqual(c.post_count(), d.post_count())
            self.assertEqual(2*b.post_count(), d.post_count())
        for group, label in ((self.group, "A"), ("fluid-spectral-g8p8", "D")):
            with self.assertRaises(ValueError):
                Motion(group, label)

    def test_volume_average(self):
        gas = np.zeros((4, 10))
        gas[:, 0] = [1., 2., 4., 1.]
        gas[:, 1] = [1., -2., 8., 4.]
        gas[:, 8] = [.125, .375, .375, .125]
        speeds = velocity(np.array([.25, .75]), gas, 1/512, False)
        np.testing.assert_array_equal(speeds, [1.75, .25])

    def test_frozen_wave(self):
        row = measure(self.group, "B", self.trace)
        self.assertEqual((row["cycles"], row["paths"]), (4, 4))
        self.assertEqual(len(row["motion"][0]["first"]), 8)

    def test_single_cycle_is_not_double(self):
        with self.assertRaises(ValueError):
            measure(self.group, "D", self.trace.replace(b"g8p16-sub1", b"g8p16-hold2", 1))

    def test_uncorrected_requires_the_advected_rate(self):
        with self.assertRaisesRegex(ValueError, "first path displacement"):
            measure(self.group.replace("fluid", "advect"), "B",
                    self.trace.replace(b"fluid-", b"advect-", 1))

    def test_match_marker_does_not_replace_physics(self):
        with self.assertRaisesRegex(ValueError, "physical history"):
            previous(self.group, "B", self.trace.replace(b"SMOOTH", b"WRONG", 1))

    def test_schedule_contrasts(self):
        rows = {name: dict(level=2, case=self.group + "-" + method, schedule=name, opening="same",
                           cycles=4*cycles, paths=4*paths, motion=[dict(first=[1.]*8) for _ in range(4)],
                           totals=dict(gd=x, total=-x))
                for x, (name, (method, cycles, paths)) in zip((1, 3, 2), CLOCKS.items())}
        result = compare_group(self.group, rows)
        self.assertEqual((result["gd"]["gas"], result["gd"]["restage"]), (2, -1))
        for field, value in (("schedule", "C"), ("paths", 8), ("opening", "other"), ("cycles", 4),
                             ("motion", [dict(first=[0.]*8) for _ in range(4)])):
            changed = deepcopy(rows)
            changed["D"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_group(self.group, changed)


if __name__ == "__main__":
    unittest.main()
