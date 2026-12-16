"""Verify periodic face reconstruction and reviewer exchanges across MPI clocks."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import plane_rows
import test_incident_close as previous
from test_opening_support import compare_builds

SOURCE = "6e3477bdedc40d8e65938f968203d60a83e76940"
BINARY = "24ea838b4afba72efbc1287238ebdd980b5c41d5a8e7738818ad553aa0aa5bf6"
RUNNER = "25a56d0fd8d7c8a66a976c37a463c5c58d90145d62dc45c8636a70c453386812"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_plane_replay").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left = {k: plane_rows.without_timing(v) for k, v in old.items()}
    right = {k: plane_rows.without_timing(plane_rows.recover(v)) for k, v in new.items()}
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class PlaneReplay(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "56e9895437496110c835b409e652d592df98c9d75dcf4b4e726357edb57ae7c2")
        self.assertEqual(sha(new), "b7ab6d9183f7037f36066271c7d083c16295188755d2551935221813d8a2a83f")
        self.assertEqual(sha(DATA / "plane_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_plane_after_restart(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("PLANES 0 2 ")))
        with self.assertRaisesRegex(ValueError, "PLANES clock"):
            replay(self.old, self.new)

    def test_prescribed_motion_skips_replay(self):
        self.new["trial-n8-r4-t2"]["ranks"][0]["diagnostics"].append("PLANES 0 5 1 1 0")
        with self.assertRaisesRegex(ValueError, "PLANES clock"):
            replay(self.old, self.new)

    def test_duplicate_summary_review(self):
        rows = self.new["trial-n4-r4-t2"]["ranks"][1]["diagnostics"]
        rows.append(next(r for r in rows if r.startswith("REVIEWS 1 4 ")))
        with self.assertRaisesRegex(ValueError, "REVIEWS clock"):
            replay(self.old, self.new)

    def altered(self, name, rank, column, reason):
        rows = self.new["trial-n4-r4-t2"]["ranks"][rank]["diagnostics"]
        i = next(i for i, s in enumerate(rows) if s.startswith(name+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column]) + 1)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_different_rank(self):
        self.altered("PLANES 1 1", 1, 1, "PLANES clock")

    def test_wrong_plane_total(self):
        self.altered("PLANES 2 3", 2, 3, "plane coverage")

    def test_changed_local_share_at_close(self):
        self.altered("PLANES 3 4", 3, 4, "plane coverage")

    def test_extra_import_after_reopening(self):
        self.altered("PLANES 0 5", 0, 5, "plane coverage")

    def test_wrong_sent_bytes(self):
        self.altered("PAIRING 1 4", 1, 9, "publication byte coverage")

    def test_wrong_received_bytes(self):
        self.altered("PAIRING 3 6", 3, 10, "publication byte coverage")

    def test_wrong_reviewer(self):
        self.altered("REVIEWS 1 8", 1, 3, "review coverage")

    def test_wrong_review_charge(self):
        self.altered("REVIEWS 3 4", 3, 8, "review byte charge")

    def test_wrong_route(self):
        self.altered("ROUTE 2 12", 2, -2, "work or exchanges changed")

    def test_wrong_traffic(self):
        self.altered("COST", 2, 5, "work or exchanges changed")

    def test_wrong_work(self):
        self.altered("COST", 1, 4, "work or exchanges changed")


class SlurmFaults(unittest.TestCase):
    def test_rejection_rollback_and_retry_on_all_ranks(self):
        doc = json.loads((DATA / "faults.json").read_bytes())
        self.assertEqual(doc["source"], "6e3477bdedc40d8e65938f968203d60a83e76940")
        self.assertEqual(doc["job"], 5414)
        self.assertEqual(doc["binary"],
                         "d8135b8577994e70fb5aa489f45f141c8eeda4282c2e2f62b1e3a6919951e44e")
        manifest = "".join(line + "\n" for line in doc["checks"])
        self.assertEqual(hashlib.sha256(manifest.encode()).hexdigest(),
                         "08359573bd1e11a2ae0861cafb30f31544ffd1605f13fdeb64ae6f6f838a940d")
        pins = {name: value for value, name in (line.split() for line in doc["checks"])}
        self.assertEqual(len(doc["ranks"]), 4)
        for rank, (opening, close) in enumerate(doc["ranks"]):
            fields = opening.split()
            self.assertEqual(fields[:5], ["REOPENFAULTS", str(rank), "checksum", "generation", "retry"])
            old, new, moved, total = map(int, fields[5:])
            self.assertEqual((moved, total), (20, 537))
            self.assertTrue(0 < old < total and 0 < new < total and old != new)
            self.assertEqual(close, f"LLOYDFAULTS {rank} checksum missing owner generation "
                                    "receipt witness rollback retry")
            self.assertEqual(hashlib.sha256((opening + "\n" + close + "\n").encode()).hexdigest(),
                             pins[f"rank-{rank}.txt"])
            self.assertEqual(hashlib.sha256(b"").hexdigest(), pins[f"rank-{rank}.log"])


class SlurmReplay(unittest.TestCase):
    def setUp(self):
        # Both routes use one build. The prior build has independent seals.
        with gzip.open(DATA / "slurm" / "timing-5413.txt.gz") as stream:
            self.prior, self.trial = json.loads(stream.read().splitlines()[1])
        self.assertEqual(self.prior["binary"], "4b2741b95aa87f152c5b4abe4d5a6f3c43f3d33e8267265ff8dfd24266b8566f")
        self.assertEqual(self.trial["binary"], self.prior["binary"])
        self.assertEqual(self.trial["checkpoint"], self.prior["checkpoint"])
        native = gzip.decompress((DATA / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(native).hexdigest(), self.trial["checkpoint"])
        old = gzip.decompress((previous.DATA / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(old).hexdigest(),
                         "6bf515637c5397d0ec93c7256bc9fe100448967b11415d871c95b54a1b1e7202")
        self.assertEqual(compare_checkpoints.compare(
            old, native, "ebb6e567f06ed2b242839c683db7bfef370f86fe2de2306ab435b6b8b9ececc3",
            self.trial["binary"]), 11214)

    def test_matched_gas_placements(self):
        # Four paired repeats. Alternate which route goes first, keeping
        # the same cores, global cut and thread count within each job.
        for nodes, job, archive_hash, manifest in (
                (1, 5413, "b71af529618a57be44a87535a4fdb0f402f2cea528cbeb4501ea0f73a03da7b9", "08b947b4a6aa94e5de6b346f540c6460a45dd86742e2008d64a83c9bf0f7d3f8"),
                (2, 5458, "de00ce65444f4405a7f6c95ed612dee240aeb84897d80b397227b4c30212d600", "4689fc705a891f05ac22d81995cd2c4e089b9ad1c9dbb1d86d1c863daf9b989b")):
            path = DATA / "slurm"/f"timing-{job}.txt.gz"
            self.assertEqual(sha(path), archive_hash)
            lines = gzip.decompress(path.read_bytes()).splitlines(keepends=True)
            self.assertEqual(len(lines), 28)
            def digest(raw):
                return hashlib.sha256(raw).hexdigest()
            self.assertEqual(digest(b"".join(lines[8:])), manifest)
            pins = {k: v for v, k in (s.decode().split() for s in lines[8:])}
            self.assertEqual(len(pins), 20)
            binds = None
            for i, order in enumerate(("prior trial", "trial prior", "trial prior", "prior trial")):
                prefix = f"timing-{job}/{i+1}/"
                label, row = lines[2*i:2*i+2]
                self.assertEqual(digest(label), pins[prefix+"order"])
                self.assertEqual(label.decode().strip(), order)
                self.assertEqual(digest(row), pins[prefix+"record.json"])
                pair = json.loads(row)
                for doc, ref, name in zip(pair, (self.prior, self.trial), ("prior", "trial"), strict=True):
                    self.assertEqual(doc["binary"], ref["binary"])
                    self.assertEqual(doc["checkpoint"], ref["checkpoint"])
                    self.assertEqual(doc["checkpoint"], pins[prefix+name+"/checkpoint"])
                    placement = [(r["node"], r["cpus"]) for r in doc["ranks"]]
                    if binds is None:
                        binds = placement
                    self.assertEqual(placement, binds)
                    self.assertEqual([n for n, _ in binds], [j*nodes//4 for j in range(4)])
                    self.assertTrue(all(len(cpus) == 2 for _, cpus in binds))
                    self.assertEqual(len({(n, c) for n, cpus in binds for c in cpus}), 8)
                    for scheduled, original in zip(doc["ranks"], ref["ranks"], strict=True):
                        self.assertEqual(scheduled["trace"], original["trace"])
                        self.assertEqual(self.untimed(scheduled), self.untimed(original))
                compare_checkpoints.histories(
                    plane_rows.without_timing(pair[0]),
                    plane_rows.without_timing(plane_rows.recover(pair[1])))

    def untimed(self, rank):
        rows = []
        for line in rank["diagnostics"]:
            fields = line.split()
            if fields[0] == "COST":
                self.assertEqual(len(fields), 6)
                self.assertTrue(0 < float(fields[2]) < float("inf") and int(fields[3]) > 0)
                fields = fields[:2] + fields[4:]
            elif fields[0] == "WINDOW":
                self.assertEqual(len(fields), 12)
                self.assertTrue(all(0 <= float(v) < float("inf") for v in fields[9:]))
                fields = fields[:9]
            elif fields[0] == "SWEEPS":
                self.assertEqual(len(fields), 7)
                self.assertGreaterEqual(int(fields[-1]), 0)
                fields = fields[:-1]
            rows.append(fields)
        return rows


if __name__ == "__main__":
    unittest.main()
