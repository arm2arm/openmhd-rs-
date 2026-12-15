"""Replay both geometry encodings, serial states and cross-layout restart."""
import gzip
import json
from pathlib import Path
import unittest

from dyadic import LLOYD_SOURCE, require, sha
from owner_histories import check_histories, totals

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_owner_lloyd").resolve() / LLOYD_SOURCE[:10]
BINARY = "7c40212e5216cb6db22536e9cca6153481d6f9bfb5f0dea9b60e29124f3ba30b"
RUNNER = "cb0062aa469db5a434d67f9e7b12117b0529e03cb754b0fed8ca0d6afa2f14d4"
CASES = (
    ("serial", False, 1, 1), ("serial", True, 1, 1),
    ("control", False, 4, 2), ("trial", False, 4, 2), ("trial", True, 4, 2),
    ("prefix", False, 2, 1), ("restart", False, 4, 2), ("trial", False, 8, 1),
)


def check(records):
    cases = [(f"{mode}-{'wave' if wave else 'gas'}-r{size}-t{workers}",
              mode, 8 if wave else 4, size, workers, mode not in ("serial", "control"))
             for mode, wave, size, workers in CASES]
    check_histories(records, cases, LLOYD_SOURCE, BINARY, RUNNER)
    full, ordinary = totals(records["control-gas-r4-t2"]["ranks"])
    new, compact = totals(records["trial-gas-r4-t2"]["ranks"])
    require(ordinary == compact and all(len(r) == 4 for r in compact), "changed compact clips")
    # Two searches at each opening, followed by one velocity publication.
    directory = 8*3*(4*(193+120+26)+60*64)
    velocity = 4*3*(8*4+73*64)
    require(new-full == directory+velocity, "prediction traffic")


class OwnerLloydReceipts(unittest.TestCase):
    def setUp(self):
        path = DATA/"reana.json.gz"
        self.assertEqual(sha(DATA/"lloyd_case.py.txt"), RUNNER)
        self.assertEqual(sha(path), "f46f28adc43be81650225d929cb2b0ea8cc7415c66b0bf20099f260a971448c0")
        self.records = json.loads(gzip.decompress(path.read_bytes()))

    def test_histories(self):
        check(self.records)

    def test_stale_checkpoint(self):
        self.records["restart-gas-r4-t2"]["case"]["parent"] = "0"*64
        with self.assertRaisesRegex(ValueError, "restart parent"):
            check(self.records)

    def test_missing_divergence(self):
        rows = self.records["trial-wave-r4-t2"]["ranks"][2]["diagnostics"]
        rows.pop(next(i for i, v in enumerate(rows) if v.startswith("DIVB ")))
        with self.assertRaisesRegex(ValueError, "divergence coverage"):
            check(self.records)

    def test_lost_register(self):
        for rank in self.records["prefix-gas-r2-t1"]["ranks"]:
            row = rank["trace"][-1].split()
            row[4] = "0"
            rank["trace"][-1] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "lost cells"):
            check(self.records)

    def test_hidden_velocity_exchange(self):
        rows = self.records["trial-gas-r4-t2"]["ranks"][0]["diagnostics"]
        i = next(i for i, v in enumerate(rows) if v.startswith("COST "))
        data = rows[i].split()
        data[-1] = str(int(data[-1]) + 1)
        rows[i] = " ".join(data)
        with self.assertRaisesRegex(ValueError, "prediction traffic"):
            check(self.records)

    def test_retain_failed_wide_trial(self):
        path = DATA/"failed-4816.json"
        self.assertEqual(sha(path), "eb97b3d9c4a3d7b6b6773238e3fbb4a59c9f3ffd42767669faf407f9f1176631")
        doc = json.loads(path.read_bytes())
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(doc["files"]["shared"], doc["files"]["incident"])

        def parse(tag):
            ranks = [dict(diagnostics=doc["counters"][f"{tag}-{r}"]) for r in range(4)]
            return totals(ranks)

        def payload(rows):
            return sum(int(line.split()[-1]) for rank in rows for line in rank)

        old, compact = parse("shared")
        new, wide = parse("incident")
        self.assertEqual(payload(wide)-payload(compact), 1011840)
        self.assertEqual(new-old, 1011840+181152)


if __name__ == "__main__":
    unittest.main()
