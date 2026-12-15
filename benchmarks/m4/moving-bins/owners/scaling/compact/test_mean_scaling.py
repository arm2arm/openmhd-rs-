"""Audit the two-node ordered-mean comparisons against their own serial build."""
import gzip
import json
import unittest

from compact_run import sha
import mean_rows
from scaling_histories import check_pairs
from test_field_mean import DATA, SOURCE

BINARY = "04df328a83ac212dbdead18a8b8f3ffb7dab0366c9db7770519bb5e07e7c4e8b"
CHECKPOINT = "e7b5619ee6ba6dba3aae763cc2f3ddac000944d5c2fec3be7c11e675c09e863f"
# Pinned at runner revision 16b6f7455a09cae1df663f72904453837fcdb179.
RUNNER = "e0ce69c906fbd7353a3eb017a0397a0a2dfe177235c994540354fcd339ebb1bf"
JOBS = (4852, 4854, 4856)


def audit(reports):
    check_pairs(reports, JOBS, SOURCE, BINARY, CHECKPOINT, RUNNER, mean_rows)


class MeanTiming(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "aa84199c5376b4f99c44266691f3128330308cfbe1b0f43f626c12cb65bc224a")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def test_native_reference_and_repeats(self):
        audit(self.reports)

    def test_wrong_parent(self):
        self.reports[2]["reference"] = JOBS[1]
        with self.assertRaisesRegex(ValueError, "reference job"):
            audit(self.reports)

    def test_wrong_order(self):
        runs = self.reports[1]["runs"]
        runs["control0"] = runs.pop("control0")
        with self.assertRaisesRegex(ValueError, "pair order"):
            audit(self.reports)

    def test_overlapping_workers(self):
        ranks = self.reports[1]["runs"]["control0"]["ranks"]
        ranks[1]["cpus"] = ranks[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "affinity overlap"):
            audit(self.reports)

    def test_missing_phase(self):
        rank = self.reports[1]["runs"]["trial1"]["ranks"][0]
        rank["diagnostics"].remove(next(s for s in rank["diagnostics"] if s.startswith("PHASE ")))
        with self.assertRaisesRegex(ValueError, "missing phase"):
            audit(self.reports)

    def test_stale_field_summary(self):
        self.reports[2]["runs"]["trial2"]["rows"]["max_rows"] += 1
        with self.assertRaisesRegex(ValueError, "altered census"):
            audit(self.reports)

    def test_wrong_receive_count(self):
        self.reports[1]["runs"]["control2"]["received"] -= 1
        with self.assertRaisesRegex(ValueError, "receive count"):
            audit(self.reports)

    def test_short_control(self):
        self.reports[1]["runs"]["control2"]["ranks"][1]["trace"].pop()
        with self.assertRaisesRegex(ValueError, "tick count"):
            audit(self.reports)


if __name__ == "__main__":
    unittest.main()
