"""Reject incomplete or altered physical histories before the six-frame extraction."""
from copy import deepcopy
import json
import unittest

from wave_errors import GUIDE, campaign, check, exact_prefix, extract


def sample(time, step):
    return dict(cells=512, step=step, time=time, volume=1., volume_mean_B=GUIDE.copy(),
                gas=[1., 0., 0., 0., 2.], gas_budget=0., scaled_mean_drift=0.,
                faces=3000, minimum_density=1., minimum_pressure=.1, A_L1=.01,
                B_L1_over_amplitude=time+.1,
                divergence_rms=dict(cell_ls=.2, face_mean=.1, face_limited=.3))


class Histories(unittest.TestCase):
    def test_recovery_begins_at_first_unfinished_window(self):
        self.assertEqual(campaign(94), "wave-45-128-b2ac54f764")
        self.assertEqual(campaign(95), "wave-95-128-from94-20261220a")
        self.assertEqual(campaign(96), campaign(95))
        for invalid in (36, 129):
            with self.assertRaises(ValueError):
                campaign(invalid)

    def setUp(self):
        self.trajectory, self.records = [], []
        for n in (1, 2):
            stamp = dict(bytes=1024, sha256=str(n)*64)
            self.trajectory.append(dict(window=n, clock=dict(start=(n-1)*.01), end=n*.01,
                                        accepted_steps=257, review=stamp))
            self.records.append(dict(window=n, review=stamp.copy(), before=sample((n-1)*.01, 0),
                                     after=sample(n*.01, 257), baseline=sample(0., 0)["gas"],
                                     parent="1"*64 if n == 2 else None,
                                     incoming="a"*64 if n == 2 else None,
                                     snapshot=("a" if n == 1 else "b")*64))

    def test_includes_initial_and_both_windows(self):
        data = check(self.records, self.trajectory)
        self.assertEqual(data["intervals"], 514)
        self.assertEqual(data["initial"], .1)
        self.assertAlmostEqual(data["last"], .12)
        self.assertEqual(data["divergence_max"]["face_limited"], .3)

    def test_exact_physical_prefix(self):
        body = json.dumps(self.records[:1], sort_keys=True, allow_nan=False).encode()
        exact_prefix(body, self.records, 1)
        for field, value in (("step", 0.), ("volume", 1), ("gas_budget", -0.)):
            changed = deepcopy(self.records)
            changed[0]["before"][field] = value
            self.assertEqual(changed, self.records)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "changed physical prefix"):
                exact_prefix(body, changed, 1)
        with self.assertRaises(ValueError):
            exact_prefix(body, [], 1)

    def test_bad_review_digest(self):
        with self.assertRaisesRegex(ValueError, "original review"):
            extract(b"{}", "travelling-1", self.trajectory[0])

    def test_wrong_predecessor_or_baseline(self):
        for k, v in (("parent", "2"*64), ("incoming", None), ("baseline", [2.]*5),
                     ("review", {}), ("window", 1)):
            rows = deepcopy(self.records)
            rows[1][k] = v
            with self.assertRaises(ValueError):
                check(rows, self.trajectory)
        with self.assertRaises(ValueError):
            check(self.records[:-1], self.trajectory)

    def test_bad_gas_or_magnetic_values(self):
        for k, v in (("gas", [1., 0., 1.e-7, 0., 2.]), ("volume_mean_B", [0.]*3),
                     ("scaled_mean_drift", .1), ("gas_budget", .1), ("minimum_density", 0.),
                     ("minimum_pressure", -1.), ("divergence_rms", {}), ("B_L1_over_amplitude", float("nan")),
                     ("step", 256), ("faces", 234), ("volume", 1.01)):
            rows = deepcopy(self.records)
            rows[1]["after"][k] = v
            with self.subTest(field=k), self.assertRaises(ValueError):
                check(rows, self.trajectory)

    def test_discontinuous_field_error(self):
        self.records[1]["before"]["B_L1_over_amplitude"] += 1.e-6
        with self.assertRaisesRegex(ValueError, "disconnected"):
            check(self.records, self.trajectory)


if __name__ == "__main__":
    unittest.main()
