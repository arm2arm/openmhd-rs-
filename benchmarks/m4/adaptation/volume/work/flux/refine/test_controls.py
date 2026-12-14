"""Cross-check the new vectorized replay against all twelve earlier direct sums."""
import gzip
import json
import unittest

import numpy as np

from replay import H, LEVELS, METHODS, MOTIONS, Replay, sha
from audit import DATA
from sweep import initial_rate
from test_flux import change


class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seal = json.loads((DATA/"checks.json").read_bytes())
        raw = (DATA/"waves.json.gz").read_bytes()
        if sha(raw) != cls.seal["archive"]:
            raise ValueError("earlier wave checksum")
        cls.runs = json.loads(gzip.decompress(raw))

    def test_all_prior_controls(self):
        for motion in MOTIONS:
            for rule in METHODS:
                case = f"{motion}-{rule}"
                for n in LEVELS:
                    key = f"{case}-{n}"
                    with self.subTest(key=key):
                        a = Replay(case, n, legacy=True).measure(self.runs[key].encode("ascii"))
                        b = self.seal["cases"][key]
                        for item in ("trace", "digest", "divergence", "entropy_decreases"):
                            self.assertEqual(a[item], b[item])
                        for name in ("gas", "particles"):
                            self.assertAlmostEqual(a["initial"][name], b["initial"][name], places=12)
                        rate = initial_rate(4, 4, rule) if motion == "drift" else 0.
                        for name in ("sampled_rate", "analytic_rate"):
                            self.assertAlmostEqual(a["initial"][name], rate, places=12)
                        for x, y in zip(a["intervals"], b["intervals"], strict=True):
                            self.assertEqual(x.keys(), y.keys())
                            for k in x:
                                self.assertAlmostEqual(x[k], y[k], places=12)
                        self.assertLessEqual(max(a["errors"].values()), 1e-10)
                        self.assertLessEqual(a["errors"]["slab"], 1e-12)
                        json.dumps(a, allow_nan=False)

    def test_corruption(self):
        case = "drift-linear"
        raw = self.runs[case+"-1"]
        for tag, idx, reason in (("GAS 0 ", 7, "gas acceleration"),
                                 ("PART 0 ", 12, "particle pairs"),
                                 ("MAGNETIC 0 ", 2, "longitudinal field"),
                                 ("FLOW ", 12, "gas integrals"),
                                 ("SMOOTH ", 2, "two gas clocks")):
            damaged = change(raw, tag, idx, "7.")
            with self.assertRaisesRegex(ValueError, reason):
                Replay(case, 1, legacy=True).measure(damaged.encode("ascii"))

    def test_clock_series(self):
        for suffix, count in (("", 1), ("-sub2", 2)):
            q = Replay("drift-linear-g8p16"+suffix, 1)
            self.assertEqual(q.windows, count)
            # Present the opposite series' counts with a plausible GCL.
            other = 3-count
            class WrongTicks:
                @staticmethod
                def take(tag):
                    return [0, 4*other, 2*other*8**3, 0.]
            q.trace = WrongTicks()
            with self.assertRaisesRegex(ValueError, "two gas clocks"):
                q.transfers(0)

    def test_bounds_and_sample_sizes(self):
        for tag in ("fixed-linear", "fixed-linear-g8p4", "drift-linear-g4p32"):
            with self.assertRaises(ValueError):
                Replay(tag, 1)
        for tag in ("fixed-constant-g4p8-sub2", "drift-spectral-g8p16-sub2"):
            trial = Replay(tag, 2)
            self.assertEqual(trial.dt, H/2)
            self.assertEqual(trial.p, 8)
            with self.assertRaisesRegex(ValueError, "case and step"):
                trial.measure(self.runs["fixed-linear-2"].encode("ascii"))


if __name__ == "__main__":
    print("NumPy", np.__version__, flush=True)
    unittest.main()
