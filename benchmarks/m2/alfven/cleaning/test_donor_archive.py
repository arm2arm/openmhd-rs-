"""Mutation tests for the portable transport ledger. Requires Python 3.10+."""
from copy import deepcopy
import unittest

from donor_archive import LIMIT, check_frame, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        stage = dict(transport=LIMIT, reverse=1., unlimited=0., generator=0., incidences=6144,
                     unresolved=6, recovered=1, near_ties=0)
        self.ticks = [dict(first=0, last=1), dict(first=1, last=3)]
        rows = [dict(**tick, old=stage.copy(), star=stage.copy()) for tick in self.ticks]
        self.report = dict(label="standing-0", job="3253", window=40, reference="abc",
                           schema="m2c-b01-donor-v3", rows=rows)

    def verify(self, report):
        return summarize(*check_frame(report, "standing-0", "abc", self.ticks))

    def test_counts_both_stages_and_shared_snapshots_once(self):
        result = self.verify(self.report)
        self.assertEqual(result["totals"]["recovered"], 4)
        self.assertEqual(result["recovered_faces"], 3)
        self.assertEqual(result["affected_snapshots"], 3)
        self.assertEqual(result["sensitive_stages"], dict(reverse=4, unlimited=0, generator=0))

    def test_missing_step_wrong_stage_and_time(self):
        for key, value in (("job", "3254"), ("label", "standing-1"), ("reference", "xyz"),
                           ("window", 40.), ("rows", []), ("schema", "m2c-b01-donor-v2")):
            with self.assertRaises(ValueError):
                self.verify(dict(self.report, **{key: value}))
        for key, value in (("first", True), ("last", 4), ("star", {})):
            report = deepcopy(self.report)
            report["rows"][1][key] = value
            with self.assertRaises(ValueError):
                self.verify(report)

    def test_bounds_and_adjacent_geometry_inventory(self):
        for key, value in (("transport", 1.01*LIMIT), ("transport", True),
                           ("reverse", float("nan")), ("generator", float("inf")),
                           ("unlimited", -1.), ("incidences", 6145), ("incidences", 6146),
                           ("unresolved", 4), ("unresolved", 7), ("recovered", 0),
                           ("near_ties", -1), ("near_ties", 6145), ("near_ties", False)):
            report = deepcopy(self.report)
            report["rows"][0]["star"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.verify(report)


if __name__ == "__main__":
    unittest.main()
