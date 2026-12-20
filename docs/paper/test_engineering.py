"""Exercise the engineering scorecard with synthetic failures and weekly cutoffs."""
from datetime import datetime, timezone
from pathlib import Path
import unittest

from engineering import START, costs, outcomes, report, rows, seconds, selected

BASE = Path(__file__).parent / "engineering"


class Scorecard(unittest.TestCase):
    def setUp(self):
        self.prs = rows(BASE / "reviews.csv")
        self.notes = rows(BASE / "outcomes.csv")

    def test_baseline_and_first_merges(self):
        first = [r for r in self.prs if 322 <= int(r["pr"]) <= 325]
        self.assertEqual(len(first), 4)
        self.assertEqual(costs(first), ["25.9", "23.4", "3.4"])
        self.assertIn("63.6 | 25.7 | 31.7", report(first, [self.notes[0]], "2026-12-20T19:05:00Z"))

    def test_initial_interval(self):
        sample = [r for r in self.prs if 322 <= int(r["pr"]) <= 328]
        notes = [r for r in self.notes if 322 <= int(r["pr"]) <= 328]
        result = report(sample, notes, "2026-12-20T19:34:35Z")
        self.assertIn("(partial) | 7 | 27.2 | 25.3 | 1.9 | 3 | 0 |", result)
        self.assertEqual([r["serial_run"] for r in sample if r["pr"] in {"326", "328"}],
                         ["50666272762", "50667141886"])

    def test_commit_and_workflow_identity(self):
        for key in ("pr", "head", "serial_run"):
            a, b = self.prs[:2]
            with self.assertRaises(ValueError):
                costs([a, {**b, key: a[key]}])

    def test_incomplete_or_reversed_timing(self):
        row = self.prs[0]
        with self.assertRaises(ValueError):
            costs([{**row, "green_utc": row["opened_utc"]}])
        with self.assertRaises(ValueError):
            report(self.prs, self.notes, row["merged_utc"])

    def test_disjoint_weeks(self):
        a = seconds(START)
        b = a + 7*86400
        boundary = datetime.fromtimestamp(b, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cohort = [{**self.prs[1], "merged_utc": boundary}]
        self.assertEqual(selected(cohort, [self.notes[0]], a, b)[0], [])
        self.assertEqual(selected(cohort, [self.notes[0]], b, b+1)[1],
                         dict(solver=1, criterion=0))

    def test_no_double_count_and_no_orphan(self):
        row = self.notes[0]
        for notes in ([row, row], [{**row, "pr": "0"}], [{**row, "evidence": " "}]):
            with self.assertRaises(ValueError):
                outcomes(self.prs, notes)

    def test_missing_and_complete_fix_pairs(self):
        row = {**self.notes[0], "failed_utc": "2026-12-20T17:00:00Z"}
        with self.assertRaises(ValueError):
            outcomes(self.prs, [row])
        counts, fixes = outcomes(self.prs, [{**row, "verified_utc": "2026-12-20T18:30:00Z"}])
        self.assertEqual(counts["criterion"], 0)
        self.assertEqual(fixes, [(row["outcome"], 1.5)])


if __name__ == "__main__":
    unittest.main()
