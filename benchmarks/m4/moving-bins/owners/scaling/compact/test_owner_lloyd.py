"""Audit MPI velocities, work distribution and serial checkpoint identity."""
import gzip
import json
from pathlib import Path
import unittest

from dyadic import LLOYD_SOURCE, sha, summarize

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_owner_lloyd").resolve() / LLOYD_SOURCE[:10]
RUNNER = "5620a157b22309632f6925992222d6bc22335b5a763ad37baf3844c64742a1d4"


class OwnerLloyd(unittest.TestCase):
    def setUp(self):
        raw = DATA/"runs.json.gz"
        self.assertEqual(sha(raw), "711a50b2c0777565369c94f072f24899e506df50efa81a90fe27763e455902f2")
        self.jobs = json.loads(gzip.decompress(raw.read_bytes()))

    def review(self):
        return summarize(self.jobs, RUNNER, LLOYD_SOURCE)

    def test_histories_and_coverage(self):
        result = self.review()
        expected = DATA/"summary.json"
        self.assertEqual(sha(expected), "6c4c4fb9cb918893991f598b9fffd143ae0ab198d989614521d681367234eb23")
        self.assertEqual(result, json.loads(expected.read_bytes()))
        self.assertEqual({j["job"] for j in self.jobs.values()}, {4832, 4833, 4834, 4835, 4836, 4837})
        for case, total in (("irregular", 537), ("small", 1536)):
            full = result[case]["shared"]
            local = result[case]["incident"]
            self.assertEqual(full["swept"], 16*total)
            self.assertEqual(local["mixed_ticks"], 12)
            self.assertEqual(local["polygon_rates"], local["support_faces"])
            self.assertEqual(local["retained"], full["retained"])
            self.assertEqual(full["support_faces"], local["moment_faces"])
            self.assertEqual(local["transpose_only"], [0]*4)
            self.assertEqual(local["column_bytes"], full["column_bytes"])
            self.assertEqual(sum(local["sent_entries"]), sum(local["received_entries"]))
            self.assertEqual(local["received_bytes"]-full["received_bytes"],
                             local["site_bytes"]+local["velocity_bytes"])
        self.assertEqual(result["irregular"]["incident"]["owner_rebuilds"], 8)
        self.assertEqual(result["small"]["incident"]["owner_rebuilds"], 0)
        prefix, restart = result["prefix"]["prefix"], result["restart"]["restart"]
        self.assertEqual(restart["pending"], 32)
        self.assertEqual(prefix["mixed_ticks"] + restart["mixed_ticks"], 12)
        self.assertEqual(prefix["owner_rebuilds"] + restart["owner_rebuilds"], 8)

    def diagnostics(self, case="irregular", tag="incident"):
        return self.jobs[case]["runs"][tag]["reports"][0]["diagnostics"]

    def reject(self, case, tag, step, field, value):
        lines = self.diagnostics(case, tag)
        pos = next(i for i, line in enumerate(lines) if line.startswith(f"PREDICTED 0 {step} "))
        original = lines[pos]
        row = original.split()
        self.assertNotEqual(row[field], value)
        row[field] = value
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "owner Lloyd census"):
            self.review()
        lines[pos] = original

    def test_missing_and_stale(self):
        self.reject("irregular", "incident", 1, 1, "1")
        self.reject("irregular", "incident", 1, 2, "2")
        lines = self.diagnostics("restart", "restart")
        lines.pop(next(i for i, line in enumerate(lines) if line.startswith("PREDICTED ")))
        with self.assertRaisesRegex(ValueError, "prediction clock"):
            self.review()

    def test_reject_rebuild_on_pending_continuation(self):
        self.reject("restart", "restart", 1, 3, "2")
        self.reject("restart", "restart", 3, 3, "0")

    def test_reject_changed_peak_or_retry(self):
        self.reject("irregular", "incident", 1, 4, "0")
        self.reject("irregular", "incident", 1, 5, "1")

    def test_no_predicted_sites_for_plane_motion(self):
        self.reject("small", "incident", 1, 3, "2")
        self.reject("small", "incident", 1, 4, "512")

    def test_detect_traffic_outside_packets(self):
        lines = self.diagnostics()
        pos = next(i for i, line in enumerate(lines) if line.startswith("COST "))
        row = lines[pos].split()
        row[-1] = str(int(row[-1])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "unexplained prediction traffic"):
            self.review()

    def test_control_cannot_exchange_coordinates(self):
        self.diagnostics("irregular", "shared").append("PREDICTED 0 1 2 64 0")
        with self.assertRaisesRegex(ValueError, "prediction clock"):
            self.review()


if __name__ == "__main__":
    unittest.main()
