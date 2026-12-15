"""Mutation tests for the portable rate reduction. Uses Python 3.10+."""
from copy import deepcopy
import unittest
import json

from advective_archive import ARCHIVE, BOUNDS, CONTROLS, LIMIT, check_rows, review


class RateTests(unittest.TestCase):
    def setUp(self):
        terms = {key: 0. for key in (*BOUNDS, *CONTROLS)}
        self.rows = [dict(first=0, last=3, predictor=0., corrector=0.,
                          old=terms.copy(), star=terms.copy())]
        self.ticks = [[0, 3]]

    def test_strict_bounds_and_independent_control_counts(self):
        self.rows[0]["star"]["omit_gradient"] = 2*LIMIT
        self.rows[0]["old"]["distortion"] = LIMIT
        self.rows[0]["star"]["jacobian"] = 2.e-12
        summary = check_rows(self.rows, self.ticks)
        self.assertEqual(summary["stages"], 2)
        self.assertEqual(summary["sensitive_stages"]["omit_gradient"], 1)
        self.assertEqual(summary["sensitive_stages"]["omit_reference"], 0)

    def test_six_original_trajectories(self):
        result = review(ARCHIVE)
        self.assertEqual(result, json.loads((ARCHIVE/"verification.json").read_bytes()))
        self.assertEqual((result["intervals"], result["cell_stages"]), (1540, 1576960))
        self.assertEqual(result["sensitive_stages"],
                         dict(omit_gradient=3080, reverse_distortion=3080, transpose=3080, omit_reference=2052))
        self.assertFalse(result["full_period"])

    def test_refuse_mutated_ledger(self):
        for key, value in (("last", 4), ("first", False), ("predictor", -1.),
                           ("corrector", 2*LIMIT), ("star", {})):
            rows = deepcopy(self.rows)
            rows[0][key] = value
            with self.assertRaises(ValueError):
                check_rows(rows, self.ticks)
        for key, value in (("jacobian", 3.e-12), ("guide", float("nan")),
                           ("transpose", float("inf")), ("raw", 1.), ("velocity", True)):
            rows = deepcopy(self.rows)
            rows[0]["old"][key] = value
            with self.assertRaises(ValueError):
                check_rows(rows, self.ticks)
        with self.assertRaises(ValueError):
            check_rows([], self.ticks)


if __name__ == "__main__":
    unittest.main()
