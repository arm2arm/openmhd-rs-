"""Exercise the physical decisions on all three original levels."""

from copy import deepcopy
from fractions import Fraction as F
import unittest

from check_two_contact_summary import (DECISION, EARLY, FOLDER, check, compare, first_pair, inputs,
                                       level_result, pinned, verdict)


class CompactChecks(unittest.TestCase):
    def setUp(self):
        self.clock, self.reference = inputs()
        self.level = pinned(FOLDER/"L9.json", EARLY["L9.json"])
        self.pair = pinned(FOLDER/"adjacent89.json", EARLY["adjacent89.json"])

    def measured(self, row):
        return level_result(9, row["origin"], row["metrics"], self.clock, self.reference)

    def test_partial(self):
        levels, pair = first_pair()
        self.assertEqual(list(levels), [8, 9])
        self.assertEqual([x["intervals"] for x in levels.values()], [415, 821])
        self.assertEqual(len(levels[9]["exposure"]), 2)
        self.assertLess(max(levels[9]["exposure"]), F(1, 1000000))
        self.assertGreater(max(pair["state"]["gas_l1"]), 0)
        self.assertLess(max(pair["exchanges"].values()), F(1, 1000000))

    def test_three_original_levels(self):
        result = check()
        self.assertEqual(result["intervals"], [415, 821, 1392])
        self.assertLess(max(result["finest_exposure"]), 1.975e-7)
        for key in ("exchanges", "gas", "field"):
            self.assertGreater(result[key][0], result[key][1])
            self.assertGreater(result[key][1], 0.)

    def test_invalid_fine_level(self):
        raw = pinned(FOLDER/"decision.json", DECISION)
        raw["origins"]["10"]["stdout"] = "a"*64
        with self.assertRaisesRegex(ValueError, "different replay"):
            verdict(raw, self.clock, self.reference)

    def test_fine_exchange_and_endpoint(self):
        for fault in ("exchange", "trend", "passed"):
            raw = pinned(FOLDER/"decision.json", DECISION)
            if fault == "exchange":
                raw["pairs"][1]["exchanges"]["scaled"]["absolute_net_with_clock_upper"][0] = "0"
            elif fault == "trend":
                raw["endpoint"]["decreasing"] = False
            else:
                raw["decreasing_and_within_tolerance"] = False
            with self.subTest(fault=fault), self.assertRaises(ValueError):
                verdict(raw, self.clock, self.reference)

    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, "three complete levels"):
            verdict(dict(schema="m2c-two-contact-physical-review-v1", origins={"8": {}, "9": {}}),
                    self.clock, self.reference)

    def test_damaged_exposure(self):
        for key in ("de_area_time", "second_area_time", "second_area_clock_bound"):
            with self.subTest(key=key):
                record = deepcopy(self.level)
                record["metrics"][key] = "1"
                with self.assertRaisesRegex(ValueError, "contact exposure"):
                    self.measured(record)

    def test_stale_clock(self):
        self.level["origin"]["prefix"] = "0"*64
        with self.assertRaisesRegex(ValueError, "level identity"):
            self.measured(self.level)

    def test_clock_allowance(self):
        for k in ("signed", "absolute_net"):
            pair = deepcopy(self.pair)
            pair["exchanges"]["scaled"][k+"_with_clock_upper"][0] = "1"
            with self.assertRaisesRegex(ValueError, "clock allowance"):
                compare(pair)

    def test_count(self):
        self.pair["exchanges"]["scaled"]["signed"].pop()
        with self.assertRaisesRegex(ValueError, "channel count"):
            compare(self.pair)

    def test_reversed_field_bounds(self):
        self.pair["state"]["field_vector_l1"] = ["2", "1"]
        with self.assertRaisesRegex(ValueError, "invalid interval"):
            compare(self.pair)

    def test_state_out_of_tolerance(self):
        self.pair["state"]["gas_max"][4] = "1/9999"
        with self.assertRaisesRegex(ValueError, "state verdict"):
            compare(self.pair)


if __name__ == "__main__":
    unittest.main()
