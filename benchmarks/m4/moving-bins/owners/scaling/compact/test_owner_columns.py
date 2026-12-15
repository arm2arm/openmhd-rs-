"""Replay owner-column transposes, measured traffic and pending restart."""
import gzip
import json
from pathlib import Path
import unittest

from dyadic import COLUMN_SOURCE, sha, summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_owner_columns").resolve() / COLUMN_SOURCE[:10]
RUNNER = "d34dc4ef4a762ba3a975cd25186c73993e288ed30334a6a854704ba5fabb333c"


class OwnerColumns(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "581adf3bc645e9340fd97b8342fc45f177f046813f6ce27110420463705ceb16")
        self.jobs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.jobs, RUNNER, COLUMN_SOURCE)

    def test_histories_and_coverage(self):
        result = self.review()
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "415c3a6f14d086838a13532b6a7266e2e24378f2bfd609549762563b0e2836d6")
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.jobs.values()}, {4658, 4659, 4660, 4661, 4662, 4663})
        for case, total in (("irregular", 537), ("small", 1536)):
            full = result[case]["shared"]
            local = result[case]["incident"]
            self.assertEqual(full["swept"], 16*total)
            self.assertEqual(local["mixed_ticks"], 12)
            self.assertEqual(local["polygon_rates"], local["support_faces"])
            self.assertEqual(local["retained"], full["retained"])
            self.assertEqual(full["support_faces"], local["moment_faces"])
            self.assertEqual(local["transpose_only"], [0]*4)
            self.assertLess(max(local["moment_faces"]), max(full["moment_faces"]))
            self.assertEqual(sum(local["sent_entries"]), sum(local["received_entries"]))
            self.assertEqual(local["received_bytes"]-full["received_bytes"],
                             sum(local["column_bytes"]) + 8*4*3*12)
            expected_counts = {"irregular":[4128,4140,4500,5532],"small":[12192,10944,10944,12192]}
            self.assertEqual(local["moment_faces"], expected_counts[case])
        restart = result["restart"]["restart"]
        self.assertEqual(restart["pending"], 32)
        self.assertEqual(restart["mixed_ticks"] + result["prefix"]["prefix"]["mixed_ticks"], 12)

    def diagnostics(self, case="irregular", tag="incident"):
        return self.jobs[case]["runs"][tag]["reports"][0]["diagnostics"]

    def change(self, index, value, message, case="irregular", step=1):
        lines = self.diagnostics(case)
        pos = next(i for i, line in enumerate(lines) if line.startswith(f"COLUMNS 0 {step} "))
        original = lines[pos]
        row = original.split()
        row[index] = str(value)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, message):
            self.review()
        lines[pos] = original

    def test_missing_and_stale(self):
        self.change(1, 1, "column step")
        self.change(2, 2, "column step")
        lines = self.diagnostics("restart", "restart")
        lines.pop(next(i for i, line in enumerate(lines) if line.startswith("COLUMNS ")))
        with self.assertRaisesRegex(ValueError, "column clock"):
            self.review()

    def test_reject_unbalanced_or_nonphysical_packets(self):
        self.change(3, -1, "negative column")
        self.change(3, 10**8, "column imbalance")
        self.change(4, 10**8, "column framing")
        self.change(5, 37, "column framing", case="small")
        self.change(3, 1, "column exchange at common close", step=4)

    def test_no_hidden_remote_moment(self):
        lines = self.diagnostics()
        pos = next(i for i, line in enumerate(lines) if line.startswith("MOMENTS 0 1 "))
        row = lines[pos].split()
        row[4] = "1"
        row[5] = str(int(row[5])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "retained foreign moment"):
            self.review()

    def test_detect_traffic_outside_packets(self):
        lines = self.diagnostics("small")
        pos = next(i for i, line in enumerate(lines) if line.startswith("COST "))
        row = lines[pos].split()
        row[-1] = str(int(row[-1])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "unexplained column traffic"):
            self.review()

    def test_control_cannot_exchange_columns(self):
        self.diagnostics("small", "shared").append("COLUMNS 0 1 4 4 296")
        with self.assertRaisesRegex(ValueError, "column clock"):
            self.review()


if __name__ == "__main__":
    unittest.main()
