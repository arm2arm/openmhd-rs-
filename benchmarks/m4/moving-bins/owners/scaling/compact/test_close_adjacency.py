"""Check transport adjacency against the complete operator and the earlier solver."""
from copy import deepcopy
from pathlib import Path
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, rows
from compare_checkpoints import histories
from plane_rows import without_timing
from adjacency_rows import audit, recover
import test_close_incidences as baseline

SOURCE = "2d8394505b12144d54294f5611c4b8d0250ee09f"
BINARY = "228b0d632e562bf0a89cb72a5aba8c92493c78e52cc3f5df99eae4aab9b58864"
FAULT = "9f11032157a8a9ae233a0745d45f28e0110fcf88f776ed408b4a3860538d46ec"
RUNNER = "d931ad9ab4e633863623bf6e2d91040024f6817a8d9560a3b59b74fa32477904"
ARCHIVE = "eb3037eb43e96c140482ca84a10cbe4b3f13200c325bb3aaa4ab439682327eeb"
DATA = ROOT / "m3_transport_adjacency" / SOURCE[:10]


class TransportAdjacency(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "adjacency_case.py.txt"
    fault_binary = FAULT

    def history_record(self, label):
        return recover(self.cases[label])[0]

    def test_ownership_traffic_and_rank_histories(self):
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r, workers=w):
                suffix = f"-n{n}-r{r}-t{w}"
                audit(self.cases["prior"+suffix], self.cases["trial"+suffix])

    def test_published_tables_match_receipts(self):
        from adjacency_tables import tables

        report = Path(__file__).with_name("TRANSPORT_ADJACENCY.md").read_text(encoding="utf-8")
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
                ("ADJACENCY 0 2", 7, "unexpected full recovery"),
                ("ADJACENCY 0 5", 5, "compact allocation"),
                ("ADJACENCY 0 6", 6, "slot width"),
                ("OPENADJ 0 5", 3, "reopened ownership"),
                ("OPENADJ 0 9", 4, "reopened ownership"),
                ("OPENADJ 0 13", 7, "reopened ownership"),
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
            entry = next(s for s in log if s.startswith("ADJACENCY 0 8 "))
            if duplicate:
                log.append(entry)
            else:
                log.remove(entry)
            with self.assertRaisesRegex(ValueError, "ADJACENCY clock"):
                audit(old, changed)
        changed = deepcopy(trial)
        trace = changed["ranks"][0]["trace"]
        j = next(i for i, s in enumerate(trace) if s.startswith("TICK 0 2 "))
        trace[j] = trace[j][:-1] + ("1" if trace[j][-1] == "0" else "0")
        with self.assertRaisesRegex(ValueError, "intermediate checkpoint"):
            audit(old, changed)


if __name__ == "__main__":
    unittest.main()
