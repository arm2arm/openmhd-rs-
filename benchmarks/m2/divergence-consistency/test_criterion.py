"""Recompute the stored decisions and check that damaged ladders change them."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

import criterion

HERE = Path(__file__).resolve().parent


class Decisions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = json.loads((HERE / "v2.json").read_text())

    def test_saved_decisions(self):
        report = criterion.reduce(self.saved["cases"])
        self.assertEqual(report, {k: v for k, v in self.saved.items() if k != "cases"})
        self.assertTrue(report["accepted"] and report["plateau"])

    def test_missing_mesh(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            criterion.reduce(self.saved["cases"][1:])

    def test_each_part_can_reject(self):
        ladder = [next(r for r in self.saved["cases"] if r["seed"] == criterion.SEEDS[0] and r["n"] == n)
                  ["controls"]["rough second order"] for n in criterion.SIZES]
        self.assertTrue(criterion.decide(ladder)["joint"])
        for operator in criterion.OPERATORS:
            bad = deepcopy(ladder)
            bad[2]["residual"][operator] = .99*bad[1]["residual"][operator]
            self.assertFalse(criterion.decide(bad)["paired"])
        bad = deepcopy(ladder)
        bad[2]["l1"] = .2*bad[0]["l1"]
        self.assertFalse(criterion.decide(bad)["joint"])


if __name__ == "__main__":
    unittest.main()
