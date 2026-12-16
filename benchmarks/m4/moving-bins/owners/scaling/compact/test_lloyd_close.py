"""Replay the clock, sealed payloads and charged MPI bytes of Lloyd closure."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints
from compact_run import require, sha
import lloyd_rows
import test_clip_review as previous
from test_opening_support import compare_builds

SOURCE = "a2de5f6873f086120bbe1fcfbbc3e5676265d008"
BINARY = "ab5b0a3ac932699f619f12813aa94da5857d5943d811aa99a6d23ccbf247d155"
RUNNER = "f4a8e20ad1741df2e5dd6357cd11875a1463646bd4cf700b1d0436256897ab9b"
HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_lloyd_close").resolve() / SOURCE[:10]


def replay(old, new):
    require(set(old) == set(new), "missing case")
    left = {k: lloyd_rows.normalize(v, False) for k, v in old.items()}
    right = {k: lloyd_rows.normalize(v, True) for k, v in new.items()}
    compare_builds(left, right, previous, SOURCE, BINARY, DATA,
                   runner=RUNNER, control_runner=previous.RUNNER)


class LloydClose(unittest.TestCase):
    def setUp(self):
        old = previous.DATA / "reana.json.gz"
        new = DATA / "reana.json.gz"
        self.assertEqual(sha(old), "133bd2bc219bf7f7d887181fed3d69e33c7e18a0809089a2806491ac5c134ef2")
        self.assertEqual(sha(new), "5dd3fd83f1b2de52743e63e8bf78a7adea461af4af852b806fc4d4e2a2409fff")
        self.assertEqual(sha(DATA / "close_case.py.txt"), RUNNER)
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_checkpoints(self):
        replay(self.old, self.new)

    def test_missing_resumed_close(self):
        rows = self.new["restart-n4-r4-t2"]["ranks"][0]["diagnostics"]
        rows.remove(next(r for r in rows if r.startswith("LLOYDFLUX 0 2 ")))
        with self.assertRaisesRegex(ValueError, "Lloyd clock"):
            replay(self.old, self.new)

    def test_prescribed_motion_needs_the_original_fluxes(self):
        self.new["trial-n8-r4-t2"]["ranks"][0]["diagnostics"].append("LLOYDFLUX 0 4 1 0 1 0")
        with self.assertRaisesRegex(ValueError, "Lloyd clock"):
            replay(self.old, self.new)

    def altered(self, name, rank, column, reason):
        rows = self.new["trial-n4-r4-t2"]["ranks"][rank]["diagnostics"]
        i = next(i for i, s in enumerate(rows) if s.startswith(name+" "))
        parts = rows[i].split()
        parts[column] = str(int(parts[column]) + 1)
        rows[i] = " ".join(parts)
        with self.assertRaisesRegex(ValueError, reason):
            replay(self.old, self.new)

    def test_wrong_owner(self):
        self.altered("LLOYDFLUX", 0, 3, "left ownership")

    def test_wrong_rank(self):
        self.altered("LLOYDFLUX", 0, 1, "Lloyd clock")

    def test_nonwriter_received_faces(self):
        self.altered("LLOYDFLUX", 2, 4, "Lloyd destination")

    def test_incomplete_ledger(self):
        self.altered("LLOYDFLUX", 0, 5, "committed face count")

    def test_changed_block_size(self):
        self.altered("LLOYDFLUX", 0, 6, "sealed block bytes")

    def test_wrong_work(self):
        self.altered("COST", 0, 4, "work or exchanges changed")

    def test_wrong_transport_charge(self):
        self.altered("COST", 2, 5, "work or exchanges changed")


class SlurmFaults(unittest.TestCase):
    def test_rejection_rollback_and_retry_on_all_ranks(self):
        doc = json.loads((DATA / "faults.json").read_bytes())
        self.assertEqual(doc["source"], "cbfa5ec5a4bdf0b866e2e5f70987e0f590d50bee")
        self.assertEqual(doc["job"], 5377)
        self.assertEqual(doc["binary"],
                         "2f7a36e1052ae2b1fbcd9fb06cc10499428d3dabb957690accef49b44072a36c")
        manifest = "".join(line + "\n" for line in doc["checks"])
        self.assertEqual(hashlib.sha256(manifest.encode()).hexdigest(),
                         "4d1b932e120d023734190178b48f1f27a49d958b185dc5b74be401d78fcdbcd2")
        pins = {name: value for value, name in (line.split() for line in doc["checks"])}
        self.assertEqual(len(doc["ranks"]), 4)
        for rank, line in enumerate(doc["ranks"]):
            self.assertEqual(line, f"LLOYDFAULTS {rank} checksum missing owner generation "
                                   "receipt witness rollback retry")
            self.assertEqual(hashlib.sha256((line + "\n").encode()).hexdigest(),
                             pins[f"rank-{rank}.txt"])
            self.assertEqual(hashlib.sha256(b"").hexdigest(), pins[f"rank-{rank}.log"])


class SlurmClose(unittest.TestCase):
    def setUp(self):
        # Both routes use one build. The prior build has independent seals.
        with gzip.open(DATA / "slurm" / "timing-5378.txt.gz") as stream:
            self.prior, self.trial = json.loads(stream.read().splitlines()[1])
        self.assertEqual(self.prior["binary"], "a03497b9de70c12bad58758e8c2e6c224ef66e24b6381b2db09d24dacf7188e9")
        self.assertEqual(self.trial["binary"], self.prior["binary"])
        self.assertEqual(self.trial["checkpoint"], self.prior["checkpoint"])
        native = gzip.decompress((DATA / "slurm" / "checkpoint.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(native).hexdigest(), self.trial["checkpoint"])
        old = gzip.decompress((previous.DATA / "slurm" / "trial.bin.gz").read_bytes())
        self.assertEqual(hashlib.sha256(old).hexdigest(),
                         "e9c29bfecf42e6b2c6486f980946f262029d2a66441e1a4b8ce58f81177b3f9a")
        self.assertEqual(compare_checkpoints.compare(
            old, native, "3d5474f908b4e92c7c84328e2b74f278f47abe5644bf8313ed3c99fb9ddd8138",
            self.trial["binary"]), 11214)

    def test_matched_gas_placements(self):
        # Four paired repeats. Alternate which route goes first, keeping
        # the same cores, global cut and thread count within each job.
        for nodes, job, archive_hash, manifest in (
                (1, 5378, "dd2081801eb80607b0f6063580bb30414d104171c64c79bbd2513f9154d8c908", "be9262785f07062761a2a0d1a99058cab0bc37b1cd46ee0fd9cc406dea09bc2d"),
                (2, 5379, "e7d21ff4533bd9a89ac194595e217bde6431cf3dc9b777c450dff1cb829ee75b", "3567e8c8ca5ce8b91489c2a83bb9fab528726d13205752b9ba5648c762e3438c")):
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
                compare_checkpoints.histories(lloyd_rows.normalize(pair[0], False),
                                              lloyd_rows.normalize(pair[1], True))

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
