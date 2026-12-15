"""Cross-build checks for mixed-clock cell and face motion."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from test_opening_support import compare_builds
import motion_rows
import test_drift_sites as previous
import test_synchronized_polygons as polygons
import test_window_inputs as measurements

SOURCE = "edd5d603e2588eb92d70f225b8e934e94552db27"
BINARY = "b874cf85df76b37ceae3baa41fe024e5084c1f514d76369d92ce7aac7be32d08"
RUNNER = "3e826f93598ea13b7680a96309a02bfe5f1cc9e0d68a28bf99534ac0c2af9bed"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_mixed_motion").resolve() / SOURCE[:10]


def replay(old, new):
    # Verify both sets of measured sweep rows before excluding elapsed time.
    left, right = {}, {}
    for name in new:
        require(polygons.census(old[name]) == polygons.census(new[name]), "polygon counts")
        require(previous.ledger(old[name]) == previous.ledger(new[name]), "drift counts")
        left[name] = motion_rows.equivalent(old[name], False)
        right[name] = motion_rows.equivalent(new[name], True)
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class MixedMotion(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "158e9ed868df470b026987caf48eb9f4a4a3c9935de58474e17c3fd41b42dfcc")
        self.assertEqual(sha(new), "e56803643b605cdbe94138f88d80463311aa6987cb87d5bb9c04388c2f98be13")
        self.assertEqual(sha(DATA/"motion_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_science_and_storage(self):
        replay(self.old, self.new)

    def test_missing_restart_row(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("SCALAR 0 1 ")))
        with self.assertRaisesRegex(ValueError, "motion coverage"):
            replay(self.old, self.new)

    def test_synchronized_fallback(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("SCALAR 1 4 512 0 0 2048")
        with self.assertRaisesRegex(ValueError, "motion coverage"):
            replay(self.old, self.new)

    def wrong_value(self, kind, column, delta, reason):
        rows = self.new["trial-n4-r8-t1"]["ranks"][1]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith(kind+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column])+delta)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_wrong_owner(self):
        self.wrong_value("SCALAR", 3, 1, "motion owner")

    def test_lost_transfer(self):
        self.wrong_value("SCALAR", 4, -1, "motion balance")

    def test_bad_face_count(self):
        self.wrong_value("SCALAR", 6, 1000, "motion faces")

    def test_unexplained_traffic(self):
        self.wrong_value("COST", 5, 1, "work or exchanges changed")

    def test_duplicate_work(self):
        self.wrong_value("COST", 4, 1, "work or exchanges changed")


class SlurmMixedMotion(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "d84590714bd6d4c35799d8d08c005ac2e7fb9b2e9f9644025ace316c893b75a0")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        jobs = (5141, 5158, 5159)
        identity = dict(
            side=16, source=SOURCE, before_source=previous.SOURCE,
            binary="9a7a5e3b9c0611e1cf8965044624b1f19bc6de6d49f41f0c3c472264c60e47e1",
            before="438739f152ea81f6d4e86973e7c844f53c1f0a11426a06f52b2030c159426e8c",
            runner="160160ef936106033595bce50787f59496d8e6c7d9ec571515d79ee7e7dbb196",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            motion_witness="467470a44c0f56b55d11c5b2bc0a28018b5b22e7bed98caf163c46348f1d1eb0",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=measurements.scaling.ROWS, reference_code=measurements.scaling.SCIENCE,
            affinity=measurements.scaling.AFFINITY, toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="54497fc93613a4ff75f9c029429b3c8e27255b29b5b0c7ee0c383647d7f846dd",
                     trial="32a37e9f52e59fdff22278a792a36a9883e474dab28354691f982b2b912fb4c2")
        normalized = []
        for doc in self.reports:
            runs = {}
            for tag, run in doc["runs"].items():
                polygons.census(run)
                candidate = tag.startswith("trial")
                runs[tag] = motion_rows.equivalent(run, candidate)
                ranks = run["case"]["ranks"]
                if ranks == 1:
                    continue
                require(run["received"] == measurements.totals(run["ranks"])[0], "raw receive count")
                if candidate:
                    rows = [s.split() for r in run["ranks"] for s in r["diagnostics"]
                            if s.startswith("SCALAR ")]
                    totals = tuple(sum(int(s[i]) for s in rows) for i in (3, 5, 6))
                    require(totals == {4: (49152, 83136, 203280), 8: (49152, 139008, 250842)}[ranks],
                            "mixed motion totals")
            normalized.append(dict(doc, runs=runs))
        measurements.check_window_pairs(normalized, jobs, identity, files)

    def test_six_pairs(self):
        self.audit_pairs()

    def test_raw_receive_counter(self):
        self.reports[1]["runs"]["trial1"]["received"] -= 32
        with self.assertRaisesRegex(ValueError, "raw receive count"):
            self.audit_pairs()

    def test_reject_motion_on_control(self):
        rows = self.reports[2]["runs"]["control2"]["ranks"][0]["diagnostics"]
        rows.append("SCALAR 0 1 512 0 0 2048")
        with self.assertRaisesRegex(ValueError, "unexpected motion"):
            self.audit_pairs()

    def test_missing_face_speed(self):
        rows = self.reports[1]["runs"]["trial0"]["ranks"][0]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith("SCALAR 0 1 "))
        rows[i] = rows[i].rsplit(" ", 1)[0]+" 0"
        with self.assertRaisesRegex(ValueError, "motion faces"):
            self.audit_pairs()

    def test_wrong_mpi_parent(self):
        self.reports[2]["before_source"] = SOURCE
        with self.assertRaisesRegex(ValueError, "runner or build"):
            self.audit_pairs()


if __name__ == "__main__":
    unittest.main()
