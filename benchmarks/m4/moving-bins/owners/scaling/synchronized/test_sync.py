"""Replay the comparison and perturb independent scientific and traffic checks."""
import json
import unittest

from review_sync import REFERENCE, archived, summarize


class SynchronizedAudit(unittest.TestCase):
    def setUp(self):
        self.jobs = archived()

    def test_summary(self):
        self.assertEqual(summarize(self.jobs), json.loads((REFERENCE/"slurm-summary.json").read_bytes()))

    def test_fault_coverage(self):
        self.jobs["direct"]["probes"].pop()
        with self.assertRaisesRegex(ValueError, "fault controls"):
            summarize(self.jobs)

    def test_wrong_parent(self):
        self.jobs["restart"]["prefix"] = self.jobs["gas"]["job"]
        with self.assertRaisesRegex(ValueError, "restart dependency"):
            summarize(self.jobs)

    def test_same_error_on_every_rank(self):
        for rank in self.jobs["small"]["runs"]["sync"]["reports"]:
            rank["trace"][1] = rank["trace"][1][:-64] + "a"*64
        with self.assertRaisesRegex(ValueError, "serial comparison"):
            summarize(self.jobs)

    def corrupt(self, name, tick, field, delta, message):
        lines = self.jobs["small"]["runs"]["sync"]["reports"][0]["diagnostics"]
        i = next(i for i, row in enumerate(lines) if row.startswith(f"{name} 0 {tick} "))
        fields = lines[i].split()
        fields[field] = str(int(fields[field])+delta)
        lines[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, message):
            summarize(self.jobs)

    def test_incomplete_ownership(self):
        self.corrupt("PHASE", 4, 5, -1, "synchronized derivative ownership")

    def test_wrong_mode(self):
        self.corrupt("SYNCROWS", 4, 3, -1, "synchronized row witness")

    def test_extra_communication(self):
        lines = self.jobs["small"]["runs"]["sync"]["reports"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("COST "))
        fields = lines[i].split()
        fields[-1] = str(int(fields[-1])+104)
        lines[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "changed bindings"):
            summarize(self.jobs)

    def test_misassigned_intermediate(self):
        self.corrupt("PHASE", 1, 5, -1, "intermediate derivative cut")

    def test_resume_clock(self):
        lines = self.jobs["restart"]["runs"]["restart"]["reports"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("SYNCROWS 0 2 "))
        lines[i] = lines[i].replace("SYNCROWS 0 2 ", "SYNCROWS 0 4 ")
        with self.assertRaisesRegex(ValueError, "missing or reordered"):
            summarize(self.jobs)


if __name__ == "__main__":
    unittest.main()
