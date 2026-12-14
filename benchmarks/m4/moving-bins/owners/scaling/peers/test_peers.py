"""Replay the comparison and perturb independent scientific and traffic checks."""
import json
import unittest

from review_peers import REFERENCE, archived, summarize


class PeerAudit(unittest.TestCase):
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
        for rank in self.jobs["small"]["runs"]["peers"]["reports"]:
            rank["trace"][1] = rank["trace"][1][:-64] + "a"*64
        with self.assertRaisesRegex(ValueError, "serial comparison"):
            summarize(self.jobs)

    def change(self, stage, field, delta, message):
        lines = self.jobs["small"]["runs"]["peers"]["reports"][0]["diagnostics"]
        i = next(i for i, row in enumerate(lines) if row.startswith("REPEATED 0 "+stage+" "))
        fields = lines[i].split()
        fields[field] = str(int(fields[field])+delta)
        lines[i] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, message):
            summarize(self.jobs)

    def test_missing_signature(self):
        self.change("screen-row", 5, -32, "peer key bytes")

    def test_changed_calls(self):
        self.change("screen-products", 6, 1, "changed bindings")

    def test_extra_vector(self):
        self.change("screen-column", 7, 24, "changed bindings")

    def test_wrong_setup_mode(self):
        lines = self.jobs["small"]["runs"]["peers"]["reports"][0]["diagnostics"]
        i = next(i for i, row in enumerate(lines) if row.startswith("SUBSCRIBE 0 1 "))
        lines[i] = lines[i].replace("SUBSCRIBE 0 1 1 ", "SUBSCRIBE 0 1 0 ")
        with self.assertRaisesRegex(ValueError, "setup clock or mode"):
            summarize(self.jobs)


if __name__ == "__main__":
    unittest.main()
