"""Validate continuous path certification against the earlier exact polynomial solver."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import unittest

from close_archive import Archive, OwnerComparison, PAIRS, ROOT, sha
from separation_tables import measurements, table
from setup_rows import audit
import test_close_setup as baseline

SOURCE = "3f86fcc1edd9a3588742c37fe38e858449e562d5"
BINARY = "e96f1cb06c3d076b8f18e544a7f58e6b03903e85d2ee12ce5cfa15770245bec0"
FAULT = "37b21355d5740a5db0373e7e7f8e5f34f3b4c5d01415034de975b3e7109e95e1"
RUNNER = "6169ca887305bca09d56fd206466c0d9b28ea22326e0b226e85d10e93311732c"
ARCHIVE = "dad61158c1ba733384d274336775d68faaf820fc1f114673cdeaff224b83cfc4"
TIMINGS = "c8095a730823d01ce5ba9c60a24c5fcc2ad868b40cbf0f82fcd8d6fda3e1262d"
PAIR = "0c8966fdb109ea4b0cec65540f00af9d9efa6e6140e2618bb4e426bc6b2de250"
DATA = ROOT / "m3_kinetic_slack" / SOURCE[:10]


class Separation(OwnerComparison, unittest.TestCase):
    current = Archive(DATA, BINARY, ARCHIVE)
    previous = Archive(baseline.DATA, baseline.BINARY, baseline.ARCHIVE)
    source = SOURCE
    runner = RUNNER
    runner_name = "setup_case.py.txt"
    fault_binary = FAULT

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        raw = gzip.decompress((DATA / "timings.json.gz").read_bytes())
        if sha(raw) != TIMINGS:
            raise ValueError("unrecognized timing receipts")
        cls.pairs = json.loads(raw)

    def history_pairs(self):
        for label in sorted(self.cases):
            if self.cases[label]["case"]["mode"] != "fault":
                yield label, label

    def test_setup_coverage_restart_and_faults(self):
        self.assertEqual(self.runner, baseline.RUNNER)
        for n, r, w in PAIRS:
            suffix = f"-n{n}-r{r}-t{w}"
            audit(self.cases["prior"+suffix], self.cases["trial"+suffix])
        self.assertEqual(self.cases["restart-n4-r4-t2"]["case"]["parent"],
                         self.cases["prefix-n4-r2-t1"]["checkpoint"])
        name = "fault-n4-r4-t1"
        self.assertEqual(self.cases[name]["faults"], self.earlier[name]["faults"])
        for events in self.cases[name]["faults"]:
            self.assertEqual(len(events), 12)

    @classmethod
    def timings(cls, pairs=None):
        return measurements(cls.pairs if pairs is None else pairs, cls.earlier, cls.cases,
                            RUNNER, PAIR)

    def test_balanced_pairs_and_report(self):
        self.assertEqual(sha((DATA / "time_pair.py.txt").read_bytes()), PAIR)
        self.assertEqual(len({p["receipt"] for p in self.pairs}), 6)
        for record in self.pairs:
            for field in ("workflow", "receipt"):
                self.assertRegex(record[field], "^[0-9a-f]{64}$")
        results = list(table(self.timings()))
        report = Path(__file__).with_name("KINETIC_SLACK.md").read_text(encoding="utf-8")
        self.assertEqual([s for s in report.splitlines() if s.startswith("| ")], results)

    def test_timing_column_order(self):
        heading, _, first, *_ = table(self.timings())

        def cells(row):
            return [s.strip() for s in row.strip("|").split("|")]

        values = dict(zip(cells(heading)[2:], cells(first)[2:], strict=True))
        for tag, record in self.pairs[0]["results"].items():
            self.assertEqual(values["Wall " + tag], f"{record['seconds']:.3f}")
            totals = [sum(float(line.split()[-1]) for line in rank["diagnostics"]
                          if line.startswith("WINDOW ")) for rank in record["ranks"]]
            self.assertEqual(values["Proof " + tag], f"{max(totals):.3f}")

    def test_sweep_timings_in_second_pair(self):
        for version, value in (("reference", "0.51"), ("filtered", "29.60")):
            totals = []
            for rank in self.pairs[1]["results"][version]["ranks"]:
                timings = [int(s.split()[-1]) for s in rank["diagnostics"]
                           if s.startswith("SWEEPS ")]
                self.assertEqual(len(timings), 16)
                self.assertGreaterEqual(min(timings), 0)
                totals.append(sum(timings))
            self.assertEqual(f"{max(totals)/1e9:.2f}", value)

    def test_recovery_is_scoped_to_two_scheduler_failures(self):
        retry = self.current.load()["recovery"]
        self.assertEqual(len(retry), 2)
        expected = {"fixed-order-2": self.pairs[2]["workflow"],
                    "tensors-trial-n4-r8-t1": self.cases["trial-n4-r8-t1"]["workflow"]}
        self.assertEqual({e["case"]: e["replacement"] for e in retry}, expected)
        for event in retry:
            self.assertEqual((event["status"], event["code"], event["reason"]),
                             ("failed", 409, "AlreadyExists"))
            self.assertNotEqual(event["workflow"], event["replacement"])
            self.assertRegex(event["workflow"], "^[0-9a-f]{64}$")
            self.assertRegex(event["spec"], "^[0-9a-f]{64}$")

    def test_reject_unmatched_timings(self):
        for label in ("workflow", "order", "tick", "clock", "duration", "proof", "binary"):
            pairs = deepcopy(self.pairs)
            p = pairs[0]
            current = p["results"]["filtered"]
            rank = current["ranks"][0]
            if label == "order":
                p["spec"]["order"].reverse()
            elif label == "workflow":
                p["workflow"] = pairs[1]["workflow"]
            elif label == "tick":
                rank["trace"].pop()
            elif label == "clock":
                rank["diagnostics"].append("WINDOW 0 1")
            elif label == "duration":
                current["seconds"] = float("nan")
            elif label == "proof":
                lines = rank["diagnostics"]
                j = next(i for i, s in enumerate(lines) if s.startswith("WINDOW "))
                lines[j] = lines[j].rsplit(" ", 1)[0] + " -1"
            elif label == "binary":
                current["case"]["binary"] = baseline.BINARY
            with self.subTest(case=label), self.assertRaises(ValueError):
                self.timings(pairs)


if __name__ == "__main__":
    unittest.main()
