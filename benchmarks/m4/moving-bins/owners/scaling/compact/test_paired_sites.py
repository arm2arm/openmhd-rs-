"""Replay the two platforms independently, then compare their common inventories."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from paired_sites import MOVING, sha, summarize, verify

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_paired_sites" / MOVING[:10]).resolve()
PINS = {
    "reana.json": "4929c4450321f686b8e7df9cefaadf92a051b6b878728994b4224ef349bd52b7",
    "slurm.json": "42e2479b3943c5ac35c4567fe4ecaad0dfce5aa80d1dfe86280fb3e1e6e8493b",
    "results.json": "7f38dbdff3a74d56711744581ab575ff527f34c3dd3076fb1f9a6b21ce28eac0",
}


class PairedSites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slurm = json.loads((DATA/"slurm.json").read_bytes())
        cls.reana = json.loads((DATA/"reana.json").read_bytes())
        cls.results = json.loads((DATA/"results.json").read_bytes())
        cls.motion = next(r for r in cls.slurm if r["mode"] == "moving" and r["shape"][0] == 16)

    def test_receipts_and_build(self):
        for leaf, pin in PINS.items():
            self.assertEqual(sha(DATA/leaf), pin)
        self.assertEqual({r["job"] for r in self.slurm}, set(range(4785, 4793)))
        self.assertEqual({r["runner"] for r in self.slurm}, {sha(HERE/"paired_sites.sh")})
        self.assertEqual(len({r["receipt"] for r in self.reana}), 22)
        for record in self.reana:
            for field in ("job", "receipt"):
                self.assertRegex(record[field], "^[a-f0-9]{64}$")

    def test_replay_each_toolchain(self):
        self.assertEqual(summarize(self.slurm, "Slurm"), self.results["Slurm"])
        self.assertEqual(summarize(self.reana, "REANA"), self.results["REANA"])

    def test_shared_inventories(self):
        for key, record in self.results["Slurm"].items():
            other = self.results["REANA"][key]
            for field in ("sites", "faces", "contacts", "received", "control", "end"):
                self.assertEqual(record.get(field), other.get(field))
            if "end" in record:
                for stage in ("euler", "heun"):
                    for field in ("written", "born", "lost"):
                        self.assertEqual(record[stage][field], other[stage][field])

    def test_real_halo_reduction_and_moving_fallback(self):
        self.assertLess(self.results["REANA"]["static 32 8 1"]["sites"], 32**3//2)
        for results in self.results.values():
            r = results["moving 16 8 1"]
            self.assertLess(r["sites"], r["end"])
            self.assertEqual(r["end"], 16**3)
            for stage in ("euler", "heun"):
                self.assertEqual((r[stage]["born"], r[stage]["lost"]), (5882, 6450))
                self.assertEqual(r[stage]["unequal"], 0)

    def test_reject_incomplete_or_duplicate_matrix(self):
        for records in (self.slurm[:-1], [self.slurm[0]]+self.slurm[:-1]):
            with self.assertRaises(ValueError):
                summarize(records, "Slurm")

    def test_reject_overlapping_workers(self):
        records = deepcopy(self.slurm)
        records[-1]["binding"][1] = records[-1]["binding"][0]
        with self.assertRaises(ValueError):
            summarize(records, "Slurm")

    def test_reject_inconsistent_receives(self):
        record = deepcopy(next(r for r in self.slurm if r["mode"] == "static"))
        record["ranks"][0][6] += 1
        with self.assertRaises(ValueError):
            verify(record)

    def test_reject_stale_or_incomplete_endpoint(self):
        for index, value in ((1, "start"), (2, "9"), (3, "1")):
            record = deepcopy(self.motion)
            words = record["ranks"][0][2].split()
            words[index] = value
            record["ranks"][0][2] = " ".join(words)
            with self.assertRaises(ValueError):
                verify(record)

    def test_reject_bad_velocity_or_swept_volume(self):
        for line, index, value in ((1, -1, "NaN"), (1, 4, "0"), (3, 8, "999999"),
                                   (4, 13, "1e-3"), (4, -1, "broken")):
            record = deepcopy(self.motion)
            words = record["ranks"][0][line].split()
            words[index] = value
            record["ranks"][0][line] = " ".join(words)
            with self.assertRaises(ValueError):
                verify(record)


if __name__ == "__main__":
    unittest.main()
