"""Audit MPI field subscriptions and the running, ordered mean."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from owner_histories import check_histories, totals
from mean_rows import census, compare

SOURCE = "cc16b02bd02a93276b1ca89949defcd39cd3f18c"
BINARY = "966201e71813fd17968073d90517af2001a7cec1df9450ffd6710bab3c862077"
RUNNER = "8605c91b670755616b5dbb57eaf2fa4aa626f11eb2252b69d55cb4746aa54fd5"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_field_mean").resolve() / SOURCE[:10]
PAIRS = ((4, 4, 2), (8, 4, 2), (8, 8, 1), (16, 4, 2), (16, 8, 1))


def cases():
    specs = [("serial", side, 1, 1) for side in (4, 8, 16)]
    specs.extend((mode, *shape) for shape in PAIRS for mode in ("control", "trial"))
    specs.extend([("prefix", 4, 2, 1), ("restart", 4, 4, 2), ("trial", 4, 8, 1), ("trial", 4, 3, 2)])
    return [(f"{mode}-n{n}-r{r}-t{t}", mode, n, r, t, mode != "serial")
            for mode, n, r, t in specs]


def check(records):
    matrix = cases()
    check_histories(records, matrix, SOURCE, BINARY, RUNNER)
    stats = {name: census(records[name]) for name, mode, *_ in matrix if mode != "serial"}
    for side, size, workers in PAIRS:
        a, b = [f"{mode}-n{side}-r{size}-t{workers}" for mode in ("control", "trial")]
        old, new = stats[a], stats[b]
        before, control = totals(records[a]["ranks"])
        after, trial = totals(records[b]["ranks"])
        require(control == trial and old["max_rows"] == side**3, "collector control")
        compare(old, new, size, before, after)
    return stats


class OrderedMean(unittest.TestCase):
    def setUp(self):
        raw = DATA/"reana.json.gz"
        self.assertEqual(sha(raw), "70612be3a59841e6216f0297b5c53df862a61b1bf81ae037017afe83ef77788e")
        self.assertEqual(sha(DATA/"mean_case.py.txt"), RUNNER)
        self.records = json.loads(gzip.decompress(raw.read_bytes()))

    def test_histories_and_coverage(self):
        stats = check(self.records)
        self.assertEqual(len(stats), 14)
        self.assertEqual(stats["prefix-n4-r2-t1"]["mixed"]+stats["restart-n4-r4-t2"]["mixed"], 12)

    def corrupt(self, name, prefix, index, error):
        lines = self.records[name]["ranks"][0]["diagnostics"]
        pos = next(i for i, line in enumerate(lines) if line.startswith(prefix+" "))
        row = lines[pos].split()
        row[index] = str(int(row[index])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, error):
            check(self.records)

    def test_uneven_last_interval(self):
        self.corrupt("trial-n4-r3-t2", "MEAN", 3, "mean coverage")

    def test_wrong_recipient(self):
        self.corrupt("trial-n16-r8-t1", "FIELD", 1, "field clock")

    def test_unexplained_import(self):
        self.corrupt("trial-n8-r4-t2", "MEAN", 4, "field imports")

    def test_stale_restart_tick(self):
        self.corrupt("restart-n4-r4-t2", "MEAN", 2, "field clock")

    def test_traffic(self):
        self.corrupt("trial-n4-r4-t2", "COST", -1, "handoff traffic")


if __name__ == "__main__":
    unittest.main()
