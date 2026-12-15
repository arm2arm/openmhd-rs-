"""Check per-rank recovery, backup custody and transfer measurements."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
import rollback_rows
from scaling_histories import check_pairs
from owner_histories import check_histories, totals
from test_field_mean import cases, PAIRS
from test_gas_fold import same_stencils

SOURCE = "16ea46018948f102df66d5bda4253db3af472d41"
BINARY = "1723fb3d61e20b5da8ac268ca5a89054b8280e0cb3956b99b713a1074c34ed88"
RUNNER = "1fba175105009a78d5a70029a78b57047d552d64bb7a3ec06ecd92f5a8a35b6e"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_owner_rollback").resolve() / SOURCE[:10]


def same_trial(control, trial):
    same_stencils(control, trial)

    def history(doc):
        return [[s for s in r["diagnostics"] if s.startswith(("FOLD ", "WRITE "))]
                for r in doc["ranks"]]

    def receipts(doc):
        return [totals_for_rank(r) for r in doc["ranks"]]

    def totals_for_rank(r):
        value, = [int(s.split()[-1]) for s in r["diagnostics"] if s.startswith("COST ")]
        return value

    require(history(control) == history(trial), "changed writer or gas handoff")
    delta = [y-x for x, y in zip(receipts(control), receipts(trial), strict=True)]
    require(delta == rollback_rows.backup(trial)["received"], "writer traffic by rank")


def repeated_migration(doc):
    size = doc["case"]["ranks"]
    sent = pending = 0
    for rank in doc["ranks"]:
        row, = [s.split() for s in rank["diagnostics"] if s.startswith("RESTORED ")]
        transfer = row[3:]
        sent += int(transfer[0])
        pending += int(transfer[2])
        replay = [s.split()[5:8] for s in rank["trace"] if s.startswith("TICK ")]
        require(len(replay) == 16 and all(
            group == (transfer if step % 4 == 2 else ["0"]*3)
            for step, group in enumerate(replay, 1)
        ), "migration replay")
    require((sent, pending) == {3: (16, 11), 8: (40, 20)}[size], "migrated registers")


def audit(records):
    matrix = cases()
    check_histories(records, matrix, SOURCE, BINARY, RUNNER)
    stats = {key: rollback_rows.census(records[key]) for key, mode, *_ in matrix if mode != "serial"}
    for name in ("trial-n4-r3-t2", "trial-n4-r8-t1"):
        repeated_migration(records[name])
    for side, size, workers in PAIRS:
        a, b = [f"{mode}-n{side}-r{size}-t{workers}" for mode in ("control", "trial")]
        same_trial(records[a], records[b])
        before, control = totals(records[a]["ranks"])
        after, trial = totals(records[b]["ranks"])
        require(control == trial and stats[a]["max_rows"] == side**3, "resident control")
        rollback_rows.compare(stats[a], stats[b], size, before, after)
    return stats


class OpeningOwners(unittest.TestCase):
    def setUp(self):
        raw = DATA/"reana.json.gz"
        self.assertEqual(sha(raw), "9d50f5c1951d5ff38f703b24ad9ee3b2e388ceca754f064d5d2946936a03bb2d")
        self.assertEqual(sha(DATA/"backup_case.py.txt"), RUNNER)
        self.records = json.loads(gzip.decompress(raw.read_bytes()))

    def test_histories_and_coverage(self):
        stats = audit(self.records)
        self.assertEqual(len(stats), 14)
        self.assertEqual(stats["prefix-n4-r2-t1"]["mixed"]+stats["restart-n4-r4-t2"]["mixed"], 12)
        for size, workers in ((4, 2), (8, 1)):
            rows = stats[f"trial-n16-r{size}-t{workers}"]
            self.assertLess(rows["max_rows"], 4096)
            self.assertEqual(rows["max_bytes"], 120+176*rows["max_rows"])
            self.assertEqual(rows["gas"]["max_rows"], 4096//size)

    def corrupt(self, name, prefix, index, error):
        lines = self.records[name]["ranks"][0]["diagnostics"]
        pos = next(i for i, line in enumerate(lines) if line.startswith(prefix+" "))
        row = lines[pos].split()
        row[index] = str(int(row[index])+1)
        lines[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, error):
            audit(self.records)

    def test_wrong_recipient(self):
        self.corrupt("trial-n4-r3-t2", "BACKUP", 1, "backup clock")

    def test_shifted_restart_tick(self):
        self.corrupt("restart-n4-r4-t2", "BACKUP", 2, "backup clock")

    def test_wrong_record_width(self):
        self.corrupt("trial-n8-r8-t1", "BACKUP", 5, "sealed block")

    def test_changed_cut_and_consistent_length(self):
        lines = self.records["trial-n16-r8-t1"]["ranks"][0]["diagnostics"]
        i = next(i for i, s in enumerate(lines) if s.startswith("BACKUP 0 2 "))
        row = lines[i].split()
        row[4] = str(int(row[4])+1)
        row[5] = str(int(row[5])+176)
        lines[i] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "opening cut changed"):
            audit(self.records)

    def test_missing_rejection(self):
        lines = self.records["trial-n4-r8-t1"]["ranks"][0]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("RESTORED ")))
        with self.assertRaisesRegex(ValueError, "rejection clock"):
            audit(self.records)

    def test_missing_transfer_on_retry(self):
        lines = self.records["trial-n4-r3-t2"]["ranks"][1]["trace"]
        index = next(i for i, line in enumerate(lines) if line.startswith("TICK 1 6 "))
        row = lines[index].split()
        row[7] = "0"
        lines[index] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "migration replay"):
            audit(self.records)

    def test_wrong_writer(self):
        self.corrupt("trial-n16-r4-t2", "WRITE", 3, "checkpoint writer")

    def test_changed_traffic(self):
        self.corrupt("trial-n8-r4-t2", "COST", 5, "writer traffic by rank")

    def test_wrong_parent(self):
        self.records["restart-n4-r4-t2"]["case"]["parent"] = "0"*64
        with self.assertRaisesRegex(ValueError, "restart parent"):
            audit(self.records)


class TwoNodeBackup(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "e640a15452bff70f8ed1faa00af6aee8747adbb354bfb9aca499182fa33d390d")
        self.runs = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        check_pairs(
            self.runs, (4957, 4958, 4959), SOURCE,
            "d1d4bcc60dee02271d9954124e7c03d5b1586de51b6d5250f364da6c8b837eff",
            "6838dbe2e84b734d5c3f8ea7e8d25d71c0181a149b7d5cf5e23bfe40800e9f4e",
            # mean_scaling.py and rollback_rows.py at 16ea46018948f102df66d5bda4253db3af472d41.
            "5d26c0cb1b5c2505009ea08583a83ae48962cc1f4e2bf2d34089b36cdf0b81f6",
            rollback_rows,
            {"gas_witness": "b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
             "backup_witness": "7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8"},
            same_trial,
        )

    def test_six_pairs(self):
        self.audit_pairs()

    def test_missing_backup_review(self):
        del self.runs[1]["backup_witness"]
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
