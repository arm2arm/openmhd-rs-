"""Replay the two ordered gas passes, including a restart with pending registers."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
import gas_rows
from scaling_histories import check_pairs
from owner_histories import check_histories, totals
from test_field_mean import cases, PAIRS

SOURCE = "8b83a0faa81929677ead06519217ce58a7f8b749"
BINARY = "d9f55a69e1ecc20c832218d2c25ad9436cf11452310c4745df3f7ba85ee96d5a"
RUNNER = "046726308a00856425509214e68831aad61d2981227c636369126924d7e8ff11"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_gas_fold").resolve() / SOURCE[:10]


def same_stencils(control, trial):
    def stencils(doc):
        return [[s for s in r["diagnostics"] if s.startswith(("MEAN ", "GAS ", "FIELD "))]
                for r in doc["ranks"]]
    require(stencils(control) == stencils(trial), "changed field or gas stencil")


def audit(records):
    matrix = cases()
    check_histories(records, matrix, SOURCE, BINARY, RUNNER)
    stats = {key: gas_rows.census(records[key]) for key, mode, *_ in matrix if mode != "serial"}
    for side, size, workers in PAIRS:
        a, b = [f"{mode}-n{side}-r{size}-t{workers}" for mode in ("control", "trial")]
        same_stencils(records[a], records[b])
        before, control = totals(records[a]["ranks"])
        after, trial = totals(records[b]["ranks"])
        require(control == trial and stats[a]["max_rows"] == side**3, "collector control")
        gas_rows.compare(stats[a], stats[b], size, before, after)
    return stats


class OrderedGas(unittest.TestCase):
    def setUp(self):
        raw = DATA/"reana.json.gz"
        self.assertEqual(sha(raw), "3bbb9a8d76588a2bdee725d356e0d83c301ee74d22b345c4a04e4505225d51f6")
        self.assertEqual(sha(DATA/"gas_case.py.txt"), RUNNER)
        self.records = json.loads(gzip.decompress(raw.read_bytes()))

    def test_histories_and_coverage(self):
        stats = audit(self.records)
        self.assertEqual(len(stats), 14)
        self.assertEqual(stats["prefix-n4-r2-t1"]["mixed"]+stats["restart-n4-r4-t2"]["mixed"], 12)
        self.assertEqual(stats["trial-n4-r3-t2"]["max_rows"], 22)
        for size, workers in ((4, 2), (8, 1)):
            self.assertEqual(stats[f"trial-n16-r{size}-t{workers}"]["max_rows"], 4096//size)

    def corrupt(self, name, prefix, index, error):
        lines = self.records[name]["ranks"][0]["diagnostics"]
        pos = next(i for i, line in enumerate(lines) if line.startswith(prefix+" "))
        row = lines[pos].split()
        row[index] = str(int(row[index])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, error):
            audit(self.records)

    def test_wrong_recipient(self):
        self.corrupt("trial-n4-r3-t2", "FOLD", 1, "fold clock")

    def test_shifted_restart_tick(self):
        self.corrupt("restart-n4-r4-t2", "FOLD", 2, "fold clock")

    def test_wrong_producer(self):
        self.corrupt("trial-n16-r8-t1", "FOLD", 4, "fold producer")

    def test_extra_import(self):
        self.corrupt("trial-n8-r4-t2", "FOLD", 6, "fold coverage")

    def test_changed_budget(self):
        self.corrupt("trial-n4-r4-t2", "COST", -1, "gas traffic")

    def test_wrong_parent(self):
        self.records["restart-n4-r4-t2"]["case"]["parent"] = "0"*64
        with self.assertRaisesRegex(ValueError, "restart parent"):
            audit(self.records)

    def test_dropped_pending(self):
        rows = self.records["restart-n4-r4-t2"]["ranks"][0]["trace"]
        fields = rows[0].split()
        fields[3] = str(int(fields[3])+1)
        rows[0] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "pending ledger"):
            audit(self.records)


class TwoNodeGas(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "19ac9035459ef5f5a3f647a5aba521b26621377ee16efe4ec0f5e008e8e0b565")
        self.runs = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        check_pairs(
            self.runs, (4862, 4882, 4883), SOURCE,
            "a26fb8c60048e3f83aa3409a187ded9f5561cbf58af9260eb6c4ea75251b67e5",
            "59baabc4c3cf56d6907ddc7dde79eb616ab6c3093169e477e83b172ca8ec1396",
            # mean_scaling.py and gas_rows.py at c208b8cc1afa3421015676bc5b9b5992c9f3e73b.
            "1e913f9dee019bab5b43c15235bf0448a97da6538cb522f2885e3329378fed3f",
            gas_rows, {"gas_witness": "b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72"},
            same_stencils,
        )

    def test_six_pairs(self):
        self.audit_pairs()

    def test_missing_gas_review(self):
        del self.runs[1]["gas_witness"]
        with self.assertRaisesRegex(ValueError, "extra witnesses"):
            self.audit_pairs()

    def test_allocation(self):
        self.runs[1]["runs"]["trial1"]["ranks"][0]["node"] = 1
        with self.assertRaisesRegex(ValueError, "placement"):
            self.audit_pairs()

    def test_altered_block(self):
        self.runs[2]["runs"]["trial0"]["rows"]["max_rows"] += 1
        with self.assertRaisesRegex(ValueError, "altered census"):
            self.audit_pairs()

    def test_missing_divergence(self):
        lines = self.runs[2]["runs"]["trial2"]["ranks"][5]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("DIVB ")))
        with self.assertRaisesRegex(ValueError, "divergence coverage"):
            self.audit_pairs()

    def test_changed_checkpoint(self):
        self.runs[2]["runs"]["control2"]["checkpoint"] = "0"*64
        with self.assertRaisesRegex(ValueError, "case or image"):
            self.audit_pairs()


if __name__ == "__main__":
    unittest.main()
