"""Cross-build checks for distributed clipping during an irregular moving window."""
import copy
import gzip
import json
from pathlib import Path
import unittest

from compact_run import require, sha
from test_opening_support import compare_builds
import test_synchronized_polygons as previous
import drift_sites

SOURCE = "029c57b509528f170fb57f14a3e26159291ef0be"
BINARY = "29e75e21c1c2233289b01d26b3a6c16860211944d02c64bcc9c9e54a1f8cde56"
RUNNER = "919a1044d8450142d194016da7bfbd2c8ebd12449595487dc49eb374a449c25a"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_drift_sites").resolve() / SOURCE[:10]


def ledger(doc):
    case = doc["case"]
    ranks, side, mode = case["ranks"], case["side"], case["mode"]
    count = {"prefix": 2, "restart": 14}.get(mode, 16)
    active = mode != "serial" and side == 4
    totals = [0]*count
    rejected = active and mode == "trial" and ranks in (3, 8)
    charges = []
    pending = sent = received = 0
    for rank, record in enumerate(doc["ranks"]):
        rows = [r.split() for r in record["diagnostics"] if r.startswith("DRIFT ")]
        require(len(rows) == (count if active else 0), "drift coverage")
        restored = [s.split() for s in record["diagnostics"] if s.startswith("RESTORED ")]
        require(len(restored) == int(rejected), "rollback receipt")
        if rejected:
            line, = restored
            require(len(line) == 6 and line[1] == str(rank), "rollback rank")
            pending += int(line[2])
            sent += int(line[3])
            received += int(line[4])
        extra = 0
        for t, fields in enumerate(rows):
            require(fields[:3] == ["DRIFT", str(rank), str(t+1)] and len(fields) == 6,
                    "drift clock")
            owned, stored, total = map(int, fields[3:])
            # At 4³ the cover includes every site. Every sender has a row.
            require(0 < owned <= stored == total == 64, "drift inventory")
            totals[t] += owned
            # One announcement per rank, one bin tag per remote owner.
            # The direct receive includes a size word for each peer.
            remote = total-owned
            announcement = 185*(ranks-1) + 4*remote
            halo = (120+8)*(ranks-1) + 56*remote
            # --reject-window takes two unprofiled advances before
            # migration and restores the same opening cut. COST counts
            # both advances as well as their successful replay.
            visits = 2 if rejected and t < 2 else 1
            extra += visits*(announcement + halo)
        charges.append((len(rows)+2*int(rejected), extra))
    if rejected:
        require(pending == 32 and sent == received > 0, "rollback cut")
    require(totals == [64 if active else 0]*count, "drift ownership")
    return charges


def replay(old, new):
    # Verify both sets of measured sweep rows before excluding elapsed time.
    left, right = copy.deepcopy(old), copy.deepcopy(new)
    for name in new:
        require(previous.census(old[name]) == previous.census(new[name]), "polygon counts")
        changes = ledger(new[name])
        for doc, candidate in ((left[name], False), (right[name], True)):
            for rank, record in enumerate(doc["ranks"]):
                rows = []
                for row in record["diagnostics"]:
                    if row.startswith("DRIFT "):
                        require(candidate, "unexpected drift")
                        continue
                    if row.startswith("SWEEPS "):
                        row = row.rsplit(" ", 1)[0]
                    if candidate and row.startswith("COST "):
                        parts = row.split()
                        require(len(parts) == 6, "cost shape")
                        work, received = changes[rank]
                        parts[4] = str(int(parts[4])-work)
                        parts[5] = str(int(parts[5])-received)
                        row = " ".join(parts)
                    rows.append(row)
                record["diagnostics"] = rows
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class DistributedDrift(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "ea89f22a0c597b6c4091e5120035a8f1d9f365775ee80fbc8a8b050233b609eb")
        self.assertEqual(sha(new), "158e9ed868df470b026987caf48eb9f4a4a3c9935de58474e17c3fd41b42dfcc")
        self.assertEqual(sha(DATA/"drift_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_science_and_storage(self):
        replay(self.old, self.new)

    def test_missing_restart_drift(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("DRIFT 0 2 ")))
        with self.assertRaisesRegex(ValueError, "drift coverage"):
            replay(self.old, self.new)

    def wrong_value(self, kind, column, delta, reason):
        rows = self.new["trial-n4-r8-t1"]["ranks"][1]["diagnostics"]
        i = next(i for i, line in enumerate(rows) if line.startswith(kind+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column])+delta)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_wrong_owner_count(self):
        self.wrong_value("DRIFT", 3, 1, "drift ownership")

    def test_wrong_site_count(self):
        self.wrong_value("DRIFT", 4, -1, "drift inventory")

    def test_unexplained_traffic(self):
        self.wrong_value("COST", 5, 1, "work or exchanges changed")

    def test_duplicate_announcement(self):
        self.wrong_value("COST", 4, 1, "work or exchanges changed")

    def test_missing_rejected_window(self):
        rows = self.new["trial-n4-r3-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("RESTORED ")))
        with self.assertRaisesRegex(ValueError, "rollback receipt"):
            replay(self.old, self.new)

    def test_cartesian_bypass(self):
        rows = self.new["trial-n16-r8-t1"]["ranks"][1]["diagnostics"]
        rows.append("DRIFT 1 1 512 1728 4096")
        with self.assertRaisesRegex(ValueError, "drift coverage"):
            replay(self.old, self.new)


class SlurmDistributedDrift(unittest.TestCase):
    def setUp(self):
        self.docs = []
        for job, pin in (
            (5119, "d89613f10c4678de087561d8cadc3eef8e590436202355fdfc402fbad17dd5cd"),
            (5120, "d356f85133a69baa9954fd6b6ff88b7a451506e745d12936176344738b4be81d"),
            (5121, "f20e6a06593e0946b864b2f6e89ec2c5bb6760334fd70da507424b4a39e945a9"),
        ):
            path = DATA/f"slurm-{job}.json"
            self.assertEqual(sha(path), pin)
            doc = json.loads(path.read_bytes())
            self.assertEqual(doc["job"], job)
            self.assertEqual(doc["source"], "2b32a1c063f34a1d452fa49524f7e4960ee7304f")
            self.assertEqual(doc["binary"], "026aaab676d89eb5f83c9aaeed61f7ca9644aad3f1c5c49f5ca480d1e69ec95f")
            self.assertEqual(doc["affinity"], "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de")
            for k, suffix in (("audit", "py"), ("script", "sh")):
                script = Path(__file__).with_name("drift_sites."+suffix)
                self.assertEqual(doc[k], sha(script))
            self.docs.append(doc)

    def test_exact_cost_and_shape(self):
        expected = [[64, 510, 297388, 286416],
                    [1728, 32746, 43574216, 42897232],
                    [1728, 32746, 43574216, 42897232]]
        for doc, target in zip(self.docs, expected, strict=True):
            self.assertEqual(drift_sites.verify(doc), target)
            mode, n, size, _ = doc["shape"]
            for row in doc["ranks"]:
                owned, resident = row[:2]
                # All nonempty peer pairs exchange at least one site
                # on these cuts. An idle rank only receives the directory.
                senders = (2 if mode == "idle" else size-1) if owned else 0
                expected_bytes = (185+8)*(size-1)+4*(n**3-owned)
                expected_bytes += 120*senders+56*(resident-owned)
                self.assertEqual(row[6]-row[7], expected_bytes)
        full, cut = self.docs[1:]
        self.assertEqual([r[:3]+r[6:8] for r in full["ranks"]],
                         [r[:3]+r[6:8] for r in cut["ranks"]])
        self.assertEqual(max(r[3] for r in cut["ranks"]), 4955)

    def test_reject_idle_site(self):
        self.docs[0]["ranks"][-1][1] = 1
        with self.assertRaisesRegex(ValueError, "idle rank"):
            drift_sites.verify(self.docs[0])

    def test_reject_replication(self):
        self.docs[1]["ranks"][0][1] = 4096
        with self.assertRaisesRegex(ValueError, "no reduction"):
            drift_sites.verify(self.docs[1])

    def test_reject_shared_core(self):
        self.docs[2]["binding"][1] = self.docs[2]["binding"][0]
        with self.assertRaisesRegex(ValueError, "CPU placement"):
            drift_sites.verify(self.docs[2])


if __name__ == "__main__":
    unittest.main()
