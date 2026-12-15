"""Verify the comparison and reject damaged ownership, restart and traffic records."""
import json
import unittest

from review_compact import REFERENCE, archived, summarize


class Checks(unittest.TestCase):
    def setUp(self):
        self.jobs = archived()

    def reject(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            summarize(self.jobs)

    def test_receipt(self):
        self.assertEqual(summarize(self.jobs), json.loads((REFERENCE/"slurm-summary.json").read_bytes()))

    def test_missing_rollback_rank(self):
        self.jobs["direct"]["probes"].pop()
        self.reject("fault controls")

    def test_wrong_parent(self):
        self.jobs["restart"]["prefix"] = self.jobs["gas"]["job"]
        self.reject("restart parent")

    def test_empty_pending_state(self):
        for rank in self.jobs["restart"]["runs"]["restart"]["reports"]:
            fields = rank["trace"][0].split()
            fields[3] = "0"
            rank["trace"][0] = " ".join(fields)
        self.reject("missing pending")

    def test_silent_substitution(self):
        for rank in self.jobs["small"]["runs"]["compact"]["reports"]:
            rank["trace"][1] = rank["trace"][1][:-64] + "a"*64
        self.reject("serial trajectory")

    def distort(self, prefix, field):
        lines = self.jobs["irregular"]["runs"]["compact"]["reports"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith(prefix))
        values = lines[i].split()
        values[field] = str(int(values[field])+1)
        lines[i] = " ".join(values)

    def test_remote_byte(self):
        self.distort("COST ", -1)
        self.reject("unexplained traffic")

    def test_prediction_disagreement(self):
        self.distort("WINDOW 0 1 ", 6)
        self.reject("different opening totals")

    def test_prediction_inventory(self):
        self.distort("WINDOW 0 1 ", 3)
        self.reject("prediction coverage")

    def test_spurious_prediction(self):
        self.distort("WINDOW 0 2 ", 6)
        self.reject("unexpected opening")

    def test_drift_difference(self):
        self.distort("CLIP 0 1 ", 7)
        self.reject("drift work")


if __name__ == "__main__":
    unittest.main()
