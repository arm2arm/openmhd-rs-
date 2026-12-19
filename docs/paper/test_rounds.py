"""Corruption controls for the fixed-layout experiments."""
from copy import deepcopy
import unittest

import rounds


class MatchedTrials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.jobs = [rounds.load(series) for series in rounds.SERIES]

    def test_paper_table(self):
        article = (rounds.HERE / "AI_NATIVE_METHODS_DRAFT.md").read_text(encoding="utf-8")
        rows = list(rounds.table())
        self.assertEqual(len(rows), 10)
        self.assertEqual(article.count("\n".join(rows)), 1)
        self.assertEqual(sum(len(x["rows"]) for group in self.jobs for x in group), 60)

    def test_incomplete_round(self):
        for i in (0, 1):
            data = deepcopy(self.jobs[i][0])
            data["rows"].pop()
            with self.assertRaisesRegex(ValueError, "execution order"):
                list(rounds.paired(rounds.SERIES[i][1], data))

    def test_unbalanced_order(self):
        data = deepcopy(self.jobs[0][1])
        data["rows"][3]["order"] = "SMT"
        with self.assertRaisesRegex(ValueError, "execution order"):
            list(rounds.paired(rounds.SERIES[0][1], data))

    def test_changed_science(self):
        for key in ("history", "final"):
            data = deepcopy(self.jobs[0][1])
            data["rows"][1][key] = "0"*64
            with self.assertRaisesRegex(ValueError, "per-rank trace"):
                list(rounds.paired(rounds.SERIES[0][1], data))

    def test_rank_identity(self):
        self.damage(0, "rank", 3, "rank sequence")

    def test_invalid_time(self):
        self.damage(1, "advance", float("nan"), "cost")

    def test_changed_operator(self):
        self.damage(0, "fits", 0, "fit count")
        self.damage(0, "proofs", 0, "trajectory checks")

    def test_residency_and_communication(self):
        self.damage(1, "indexed", 1, "resident trajectories")
        self.damage(1, "received", 2, "trajectory traffic")

    def damage(self, series, key, wrong, message):
        job = deepcopy(self.jobs[series][0])
        job["rows"][1]["ranks"][0][key] = wrong
        with self.assertRaisesRegex(ValueError, message):
            list(rounds.paired(rounds.SERIES[series][1], job))


if __name__ == "__main__":
    unittest.main()
