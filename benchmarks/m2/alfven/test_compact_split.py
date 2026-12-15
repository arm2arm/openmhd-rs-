"""Controls for the compact moving-wave review."""

from itertools import product
import math
import unittest

from compact_split import EXPECTED, MODES, WIDTHS, check_baseline, check_opening, join, reference
from oblique_wave import GUIDE, K
from review_split_boost_step import PROFILES
from split_projection import compare_arms
from split_symbol import curl, modes, physical
from test_split_projection import synthetic, word


def trace(arm):
    d, _, target, states = modes(8, WIDTHS[arm])
    potential = states["projected"]
    field = curl(d, potential)
    rows = []
    for i, point in enumerate(product([j/16 for j in range(1, 16, 2)], repeat=3)):
        z = [*point] + [0.]*32
        phase = math.fsum(k*x for k, x in zip(K, point))
        z[12:15] = physical(potential, phase)
        for start, source in ((16, field), (26, target)):
            z[start:start+3] = [x+y for x, y in zip(GUIDE, physical(source, phase))]
        rows.append(f"CELL {i:032x} 0 0 0 " + " ".join(map(word, z)))
    return rows


class CompactSplitTests(unittest.TestCase):
    def test_correct_width_and_complete_grid(self):
        for arm in MODES:
            rows = trace(arm)
            record = check_opening(rows, arm, EXPECTED[arm])
            self.assertEqual(list(record.values()), [0., 0., 0.])
            with self.assertRaisesRegex(ValueError, "complete opening grid"):
                check_opening(rows[:-1], arm, EXPECTED[arm])
            with self.assertRaisesRegex(ValueError, "Fourier L1"):
                check_opening(rows, arm, EXPECTED[arm]+1e-8)
        with self.assertRaisesRegex(ValueError, "disagree"):
            check_opening(trace("projected"), "compact", EXPECTED["compact"])

    def test_corrupt_components_with_same_reported_L1(self):
        for index in (12, 16, 26):
            rows = trace("compact")
            words = rows[0].split()
            words[5+index] = word(1.5)
            rows[0] = " ".join(words)
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "disagree"):
                check_opening(rows, "compact", EXPECTED["compact"])

    def test_replay_bound_to_raw_digest_and_length(self):
        original = reference()["standing-0"]["projected"]
        check_baseline(original, original)
        for key in ("native_bytes", "raw_sha256"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "byte-identical"):
                check_baseline(dict(original, **{key: None}), original)

    def test_profiles_cannot_be_substituted(self):
        self.assertNotEqual(*[PROFILES[m] for m in MODES.values()])
        old = synthetic("projected", EXPECTED["projected"])
        new = synthetic("projected", EXPECTED["compact"])
        with self.assertRaisesRegex(ValueError, "method pair"):
            compare_arms(old, new, modes=MODES, opening_l1=EXPECTED["projected"])
        new["case"]["args"][0] = MODES["compact"]
        pair = compare_arms(old, new, modes=MODES, opening_l1=EXPECTED["projected"])
        self.assertGreater(pair["final_change"]["fractional_L1_reduction"], .8)
        with self.assertRaisesRegex(ValueError, "method pair"):
            compare_arms(old, new)
        with self.assertRaisesRegex(ValueError, "three frames"):
            join({})


if __name__ == "__main__":
    unittest.main()
