"""Check both site halos, the retry path and the matched sweep inventories."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from narrow_sites import SOURCE, previous, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_narrow_sites" / SOURCE[:10]).resolve()
PINS = {
    "reana.json": "be3d2e7f5c0210d2e2dd18b16772f312614fb9bb33dad0b2678815c353b1a3d8",
    "slurm.json": "5c425b6426148f04e256fd2ffa68f1a47fd071a377472d0c7f3e42ae4259371a",
    "results.json": "f202418109cac361439cf4afb09af86c0949c052b8dc6febfc6a8a615e0189a6",
}


class NarrowSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slurm = json.loads((DATA/"slurm.json").read_bytes())
        cls.reana = json.loads((DATA/"reana.json").read_bytes())
        cls.results = json.loads((DATA/"results.json").read_bytes())
        cls.prior = previous("Slurm")
        cls.moving = next(r for r in cls.slurm if r["mode"] == "moving" and r["shape"][0] == 16)
        cls.retry = next(r for r in cls.slurm if r["mode"] == "retry")

    def test_receipts_and_build(self):
        for leaf, pin in PINS.items():
            self.assertEqual(sha(DATA/leaf), pin)
        self.assertEqual({r["job"] for r in self.slurm}, {4806, 4807, 4808, 4809, 4810})
        self.assertEqual({r["runner"] for r in self.slurm}, {sha(HERE/"narrow_sites.sh")})
        self.assertEqual(len({r["receipt"] for r in self.reana}), 19)

    def test_replay_each_toolchain(self):
        self.assertEqual(summarize(self.slurm, "Slurm"), self.results["Slurm"])
        self.assertEqual(summarize(self.reana, "REANA"), self.results["REANA"])
        for key, record in self.results["Slurm"].items():
            self.assertEqual(record, self.results["REANA"][key])

    def test_peak_counts_and_moving_limit(self):
        r = self.results["REANA"]["static 32 8 1"]
        self.assertEqual((r["peak"], r["wide_sites"], r["faces"]), (8000, 13528, 261886))
        self.assertLess(r["received"], r["wide_received"])
        for summary in self.results.values():
            r = summary["moving 16 8 1"]
            self.assertEqual((r["peak"], r["end"], r["wide_end"]), (1728, 4096, 4096))
            self.assertFalse(r["retried"])
            self.assertTrue(summary["retry 8 4 1"]["retried"])

    def test_reject_incomplete_or_duplicate_matrix(self):
        for records in (self.slurm[:-1], [self.slurm[0]]+self.slurm[:-1]):
            with self.assertRaises(ValueError):
                summarize(records, "Slurm")

    def test_reject_changed_cut_or_source(self):
        for key, value in (("binding", [[0, [0]]]*4), ("source", "0"*40)):
            records = deepcopy(self.slurm)
            records[0][key] = value
            with self.assertRaises(ValueError):
                summarize(records, "Slurm")

    def reject(self, case, rank, line, field, value):
        record = deepcopy(case)
        row = record["ranks"][rank][line].split()
        self.assertNotEqual(row[field], value)
        row[field] = value
        record["ranks"][rank][line] = " ".join(row)
        with self.assertRaises(ValueError):
            verify(record, self.prior)

    def test_reject_false_retry_and_missing_vote(self):
        self.reject(self.moving, 0, 0, 4, "1")
        self.reject(self.retry, 3, 0, 4, "0")
        self.reject(self.retry, 2, 1, 5, "1")
        self.reject(self.retry, 1, 1, 7, "0")

    def test_reject_changed_sweep_and_endpoint(self):
        self.reject(self.moving, 0, 5, -1, "wrong")
        self.reject(self.moving, 1, 6, 9, "999999")
        self.reject(self.moving, 0, 3, 3, "0")
        self.reject(self.moving, 0, 4, 4, "0")

    def test_reject_missing_vote_bytes(self):
        # Remove the same vote from the two recorded byte counts. Merely
        # comparing the pair would miss a common transport accounting error.
        record = deepcopy(self.moving)
        for line, field in ((0, 5), (7, -4)):
            row = record["ranks"][0][line].split()
            row[field] = str(int(row[field])-26)
            record["ranks"][0][line] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "vote framing"):
            verify(record, self.prior)


if __name__ == "__main__":
    unittest.main()
