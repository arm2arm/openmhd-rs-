"""Audit the paired two-node MPI results."""
import json
import unittest

from review_slurm import REFERENCE, archived, summarize


class TwoNodeAudit(unittest.TestCase):
    def setUp(self):
        self.jobs = archived()

    def test_summary(self):
        self.assertEqual(summarize(self.jobs), json.loads((REFERENCE/"slurm-summary.json").read_bytes()))

    def test_wrong_parent(self):
        self.jobs["restart"]["prefix"] = self.jobs["gas"]["job"]
        with self.assertRaisesRegex(ValueError, "restart dependency"):
            summarize(self.jobs)

    def test_bad_rank_binding(self):
        ranks = self.jobs["small"]["runs"]["potential"]["reports"]
        ranks[1].update(node=ranks[0]["node"], cpus=ranks[0]["cpus"])
        with self.assertRaisesRegex(ValueError, "rank affinity"):
            summarize(self.jobs)

    def test_changed_binary(self):
        self.jobs["r2"]["binary"] = "0"*64
        with self.assertRaisesRegex(ValueError, "solver or launch order"):
            summarize(self.jobs)

    def test_unbalanced_exchange(self):
        lines = self.jobs["small"]["runs"]["potential"]["reports"][0]["diagnostics"]
        i = next(i for i, row in enumerate(lines) if row.startswith("POTENTIAL "))
        row = lines[i].split()
        row[-1] = str(int(row[-1]) + 1)
        lines[i] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "ownership or row balance"):
            summarize(self.jobs)

    def test_changed_trace(self):
        for rank in self.jobs["small"]["runs"]["potential"]["reports"]:
            rank["trace"][1] = rank["trace"][1][:-64] + "a"*64
        with self.assertRaisesRegex(ValueError, "serial comparison"):
            summarize(self.jobs)


if __name__ == "__main__":
    unittest.main()
