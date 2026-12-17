"""Check direct sparse setup against the complete setup and the earlier solver."""
from copy import deepcopy
from pathlib import Path
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows
from compare_checkpoints import histories
from plane_rows import without_timing
from setup_rows import audit, recover
import test_close_adjacency as baseline

SOURCE = "edd7953e54ebb7d7a7a4aca022877ad92587fa8f"
BINARY = "efee49843f16cbc941339f613eefd081cdd7176e7abd965f8d1e0c1afcfe3a87"
FAULT = "66fccffa7e9c5383866e47dabc201b748a108f0ce609ec70773f2bb4290306d5"
RUNNER = "6169ca887305bca09d56fd206466c0d9b28ea22326e0b226e85d10e93311732c"
ARCHIVE = "b9ffc3a5019ff2ebac3d0f995b913d204d10a4aaead9bb7dc53db32d79be9876"
DATA = ROOT / "m3_sparse_setup" / SOURCE[:10]


class SparseSetup(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "setup_case.py.txt"
    fault_binary = FAULT

    def history_record(self, label):
        return recover(self.cases[label])[0]

    def test_ownership_traffic_and_rank_histories(self):
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r, workers=w):
                suffix = f"-n{n}-r{r}-t{w}"
                audit(self.cases["prior"+suffix], self.cases["trial"+suffix])

    def test_published_tables_match_receipts(self):
        from setup_tables import tables

        report = Path(__file__).with_name("SPARSE_SETUP.md").read_text(encoding="utf-8")
        expected = [line for group in tables(self.current.load()) for line in group]
        actual = [line for line in report.splitlines() if line.startswith("| ") and line[2:3].isdigit()]
        self.assertEqual(actual, expected)

    def test_changed_rank_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        for label in ("prefix-n4-r2-t1", "restart-n4-r4-t2"):
            old = without_timing(self.earlier[label])
            new, _, _ = recover(self.cases[label])
            old["case"] = new["case"]
            histories(old, new)
        label = "fault-n4-r4-t1"
        expected = self.earlier[label]["faults"]
        self.assertEqual(len(expected), 4)
        self.assertEqual(self.cases[label]["faults"], expected)
        for i, events in enumerate(expected):
            self.assertIn(f"SIDEFAULTS {i} surface rollback retry", events)
            self.assertIn(f"TENSORFAULTS {i} finite missing rollback retry common flux", events)

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r3-t2"]
        trial = self.cases["trial-n4-r3-t2"]
        for tag, column, why in [
                ("FITSETUP 0 2", 7, "unexpected full recovery"),
                ("FITSETUP 0 5", 5, "sparse setup changed at transport"),
                ("FITSETUP 0 6", 6, "setup slot width"),
                ("FITSETUP 0 6", 8, "degree storage"),
                ("FITSETUP 0 6", 9, "periodic identities"),
                ("FITSETUP 0 6", 10, "periodic identities"),
                ("FITSETUP 0 6", 11, "periodic identities"),
                ("OPENSETUP 0 5", 3, "reopened ownership"),
                ("OPENSETUP 0 9", 4, "reopened ownership"),
                ("OPENSETUP 0 13", 7, "reopened ownership"),
                ("OPENSETUP 0 13", 9, "reopened ownership"),
                ("LINEAR 0 4", 3, "operator fits"),
                ("PLANES 0 4", 3, "operator sides"),
                ("COST 0", -1, "receive total")]:
            with self.subTest(tag=tag, column=column):
                changed = deepcopy(trial)
                log = changed["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(log) if s.startswith(tag+" "))
                fields = log[j].split()
                fields[column] = str(int(fields[column])+1)
                log[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, why):
                    audit(old, changed)
        for duplicate in (True, False):
            changed = deepcopy(trial)
            log = changed["ranks"][0]["diagnostics"]
            entry = next(s for s in log if s.startswith("FITSETUP 0 8 "))
            if duplicate:
                log.append(entry)
            else:
                log.remove(entry)
            with self.assertRaisesRegex(ValueError, "FITSETUP clock"):
                audit(old, changed)
        changed = deepcopy(trial)
        trace = changed["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(trace) if s.startswith("TICK 0 2 "))
        trace[j] = trace[j][:-1] + ("1" if trace[j][-1] == "0" else "0")
        with self.assertRaisesRegex(ValueError, "intermediate checkpoint"):
            audit(old, changed)


if __name__ == "__main__":
    unittest.main()
