"""Replay the REANA closing projection tests and check their native files."""
from copy import deepcopy
import gzip
import hashlib
import json
import math
import struct
from pathlib import Path
import unittest

from close_matrix import audit
import compare_checkpoints as images


SOURCE = "394f95f3ce21046f1c6b532194a8fac63335df79"
BINARY = "4c11ae4134a013c02a1e5142fd8b4c82caa4c2aa715554b5984a4a7361752a3d"
FAULT = "bf4a74410e91488d154d6fc6f7d3ed54ff9127399483f037436d0b18715343fb"
RUNNER = "04087c16268a0eddcd192c20d31e3e216b6ce03ca18ce79d34f22ed9d85d6846"
RETRY = "b136fd784d03c8ce4eb60f62db03709be07a6d64fe9cf9e640e3eb9e987a4812"
ARCHIVE = "0e12604a8188bd1b824d39ef69d4048905c3834ca4ade46eb3a53c548e10a2c2"
ROOT = Path(__file__).resolve().parents[6] / "tests/reference"
DATA = ROOT / "m3_owner_close_matrix" / SOURCE[:10]
EARLIER = ROOT / "m3_owner_gas_close/a6d0bba949/slurm"
PREVIOUS = "52e1d866165424d23564d9c4907834a234e42068748c8dc038c01e2ef3bbcd2a"
PAIRS = [(4, 3, 2), (4, 4, 2), (4, 8, 1), (8, 4, 2), (8, 8, 1)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_native(doc):
    return gzip.decompress((DATA / (doc["checkpoint"]+".bin.gz")).read_bytes())


def rows(record, field, kind):
    return [s.split() for s in record[field] if s.startswith(kind+" ")]


class CloseMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = gzip.decompress((DATA / "reana.json.gz").read_bytes())
        if sha(raw) != ARCHIVE:
            raise ValueError("unrecognized receipts")
        archive = json.loads(raw)
        cls.cases = archive["cases"]
        cls.builds = archive["builds"]
        cls.failed = archive["failed"]

    def test_build_and_case_identity(self):
        self.assertEqual(sha((DATA / "matrix_case.py.txt").read_bytes()), RUNNER)
        self.assertEqual(sha((DATA / "narrow_case.py.txt").read_bytes()), RETRY)
        self.assertEqual(self.builds["mpi"]["moving-owners-mpi"], BINARY)
        self.assertEqual(self.builds["mpi"]["moving-face-faults"], FAULT)
        self.assertEqual(len(self.builds["mpi"]["logs"]), 8)
        self.assertEqual(len(self.builds["workspace"]["logs"]), 3)
        labels = {f"{tag}-n{n}-r{r}-t{w}" for n, r, w in PAIRS for tag in ("prior", "trial")}
        labels.update(["serial-n4-r1-t1", "serial-n8-r1-t1", "prefix-n4-r2-t1",
                       "restart-n4-r4-t2", "fault-n4-r4-t1"])
        self.assertEqual(set(self.cases), labels)
        self.assertEqual(len({d["workflow"] for d in self.cases.values()}), len(labels))
        self.assertEqual(len({d["receipt"] for d in self.cases.values()}), len(labels))
        for label, doc in self.cases.items():
            c = doc["case"]
            self.assertEqual(label, f"{c['mode']}-n{c['side']}-r{c['ranks']}-t{c['workers']}")
            driver = RETRY if label in self.failed else RUNNER
            self.assertEqual((c["source"], c["runner"], c["wave"]), (SOURCE, driver, False))
            self.assertEqual(c["binary"], FAULT if c["mode"] == "fault" else BINARY)
            self.assertRegex(doc["receipt"], "^[0-9a-f]{64}$")
            self.assertRegex(doc["workflow"], "^[0-9a-f]{64}$")

    def test_narrow_prediction_replay(self):
        # The first driver incorrectly required all sites at every opening.
        # Check each peak from both failed runs against its fresh replay.
        self.assertEqual(set(self.failed), {"prior-n8-r8-t1", "trial-n8-r8-t1"})
        peaks = [498, 494, 498, 498, 498, 512, 512, 512]
        for label, old in self.failed.items():
            fresh = self.cases[label]
            self.assertEqual(old["status"], "failed")
            self.assertEqual(old["reason"], "prediction phase")
            self.assertNotEqual(old["workflow"], fresh["workflow"])
            self.assertEqual(old["case"], dict(fresh["case"], runner=RUNNER))
            self.assertEqual(old["checkpoint"], fresh["checkpoint"])
            for i, (a, b) in enumerate(zip(old["ranks"], fresh["ranks"], strict=True)):
                self.assertEqual(a["trace"], b["trace"])
                for key in ("PREDICTED", "CLOSEMATRIX", "LLOYD", "OPENROWS", "CLOSEGAS"):
                    self.assertEqual(rows(a, "diag", key), rows(b, "diagnostics", key))
                prediction = rows(b, "diagnostics", "PREDICTED")
                self.assertEqual(len(prediction), 16)
                for t, marks in enumerate(prediction, 1):
                    self.assertEqual(marks[1:3], [str(i), str(t)])
                    want = [2, 512 if t == 1 else peaks[i], 0] if t % 4 == 1 else [0]*3
                    self.assertEqual(list(map(int, marks[3:])), want)
                opened = rows(b, "diagnostics", "OPENROWS")
                lloyd = rows(b, "diagnostics", "LLOYD")
                self.assertEqual([int(v[2]) for v in opened], [5, 9, 13])
                self.assertEqual([int(v[2]) for v in lloyd], [1, 5, 9, 13])
                owned = [64]+[int(v[4]) for v in opened]
                for cut, work in zip(owned, lloyd, strict=True):
                    self.assertEqual(int(work[3]), 2*cut)

    def test_native_and_clock(self):
        for label, doc in self.cases.items():
            case = doc["case"]
            mode, side = case["mode"], case["side"]
            if mode == "fault":
                continue
            with self.subTest(case=label):
                self.assertTrue(0 < doc["seconds"] < math.inf)
                native = read_native(doc)
                self.assertEqual(sha(native), doc["checkpoint"])
                images.survey(native, BINARY)
                reference = self.cases[f"serial-n{side}-r1-t1"]
                offset = 2 if mode == "restart" else 0
                end = 2 if mode == "prefix" else 16
                if end == 16:
                    self.assertEqual(native, read_native(reference))
                ticks = rows(reference["ranks"][0], "trace", "TICK")[offset:end]
                self.assertEqual(len(ticks), end-offset)
                self.assertEqual(len(doc["ranks"]), case["ranks"])
                for i, rank in enumerate(doc["ranks"]):
                    actual = rows(rank, "trace", "TICK")
                    self.assertEqual(actual[-1][-1], doc["checkpoint"])
                    self.assertEqual(len(actual), len(ticks))
                    for t, (a, b) in enumerate(zip(actual, ticks, strict=True), 1):
                        self.assertEqual(a[:3], ["TICK", str(i), str(t)])
                        self.assertEqual(len(a), 20)
                        self.assertEqual(a[8:-1], b[8:-1])
                        self.assertEqual(float(a[8]), (t+offset)*2.**(-23 if side == 4 else -27))
                        self.assertTrue(all(math.isfinite(float(z)) for z in a[8:-1]))
                        self.assertGreater(min(map(float, a[14:16])), 0)
                        for value, bound in zip(a[16:19], (1e-12, 1e-10, 1e-9), strict=True):
                            self.assertTrue(0 <= float(value) <= bound)

    def test_earlier_mpich_states(self):
        # The earlier 8^3 case was a wave. Only the irregular 4^3 gas
        # and the pending restart have same-platform predecessors here.
        base = ROOT / "m3_compact_columns/9caf39307f"
        binary = "3ba5da8dc4a59aae22878a567c0b220dc5045e1baffa864d4c9761bda6de9989"
        for label, size, key in [
                ("serial-n4-r1-t1", 11214, "19a74a8fc98136a4459b147bd8ec6d5358057ae27779f79e13ec5c0678ffc606"),
                ("prefix-n4-r2-t1", 180598, "9f82cc4196a9a38e9d865311b222865f2680d8df2d5d44143da443c049a7ccb9")]:
            old = gzip.decompress((base / (key+".bin.gz")).read_bytes())
            self.assertEqual(sha(old), key)
            new = read_native(self.cases[label])
            self.assertEqual(images.compare(old, new, binary, BINARY), size)

    def test_platform_difference(self):
        # Record disagreements separately. Never let a cross-platform
        # tolerance relax the bitwise checks on a single installation.
        for side, job, size, count, signature in [
                (4, 5650, 11214, 310, "2b59f7bc622e0508ce8b2c11c2b743bee8bca33ebd597c291d857256473322d1"),
                (8, 5652, 86478, 2113, "db8867b7318a2891d38ec1ea71c6d992ba65093edb7a3c6c5400259a5b2dc3fa")]:
            old = gzip.decompress((EARLIER / str(job) / "checkpoint.bin.gz").read_bytes())
            new = read_native(self.cases[f"serial-n{side}-r1-t1"])
            a, b = b"".join(images.survey(new, BINARY)), b"".join(images.survey(old, PREVIOUS))
            self.assertEqual((len(a), len(b)), (size, size))
            changes = [struct.pack("<QBB", i, x, y)
                       for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
            self.assertEqual((len(changes), sha(b"".join(changes))), (count, signature))

            def cells(raw):
                end = 40 + images.word(raw, 32) - 72
                start = end - 160*side**3
                self.assertEqual(images.word(raw, end), 32)
                self.assertEqual(images.word(raw, start-8), side**3)
                return struct.iter_unpack("<QQ3d3q12d", raw[start:end])

            # IDs, positions, windings and all five conserved gas values.
            for x, y in zip(cells(new), cells(old), strict=True):
                self.assertEqual(x[:8], y[:8])
                self.assertEqual(x[11:16], y[11:16])

    def test_projection_pairs(self):
        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r):
                prior, trial = [self.cases[f"{m}-n{n}-r{r}-t{w}"] for m in ("prior", "trial")]
                totals = audit(prior, trial)
                self.assertEqual(list(totals), [4, 8, 12, 16])
                for group in totals.values():
                    _, dense, rows_kept, cols, linear, faces, fits = zip(*group, strict=True)
                    self.assertEqual(sum(dense), r*sum(rows_kept))
                    self.assertEqual(sum(dense), r*sum(cols))
                    expected = {(4, 3): 169, (4, 4): 206, (4, 8): 291,
                                (8, 4): 1147, (8, 8): 1528}
                    self.assertEqual(sum(linear), expected[n, r])
                    self.assertEqual(sum(rows_kept), {4: 4096, 8: 120802}[n])
                    self.assertEqual((sum(faces), sum(fits)), (0, 0))
                restored = [x for rank in trial["ranks"]
                            for x in rows(rank, "diagnostics", "RESTORED")]
                if n == 4 and r in (3, 8):
                    self.assertEqual([int(x[1]) for x in restored], list(range(r)))
                    pending, sent, got, moved = map(sum, zip(
                        *(list(map(int, x[2:])) for x in restored), strict=True))
                    self.assertEqual(pending, 32)
                    self.assertEqual(sent, got)
                    self.assertGreater(moved, 0)
                else:
                    self.assertEqual(restored, [])

    def test_restart_and_fault_recovery(self):
        restart = self.cases["restart-n4-r4-t2"]
        self.assertEqual(restart["case"]["parent"], self.cases["prefix-n4-r2-t1"]["checkpoint"])
        resume = [row for rank in restart["ranks"] for row in rows(rank, "trace", "RESUME")]
        self.assertEqual([int(x[1]) for x in resume], list(range(4)))
        self.assertEqual(sum(int(x[2]) for x in resume), 64)
        self.assertEqual(sum(int(x[3]) for x in resume), 32)
        faults = self.cases["fault-n4-r4-t1"]["faults"]
        self.assertEqual(len(faults), 4)
        for i, (a, b) in enumerate([(165, 206), (166, 204), (196, 191), (282, 199)]):
            self.assertEqual(faults[i], [
                f"COLUMNFAULTS {i} order clock value missing retry",
                f"STENCILFAULTS {i} gas potential limit rank flow retry {a} {b} 20 537",
                f"MATRIXFAULTS {i} peak rollback retry",
                f"GASFAULTS {i} value echo digest rollback retry",
                f"WRITERFAULTS {i} order tick value missing clock rollback retry",
                f"LLOYDFAULTS {i} checksum missing owner generation receipt witness rollback retry"])

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r4-t2"]
        for tag, column, why in [
                ("CLOSEMATRIX 0 4", 3, "projection storage"),
                ("CLOSEMATRIX 0 4", 4, "closing ownership"),
                ("CLOSEMATRIX 0 4", 5, "closing ownership"),
                ("CLOSEMATRIX 0 4", -1, "retained coefficients"),
                ("CLOSEMATRIX 0 4", 8, "opening reuse"),
                ("CLOSEMATRIX 0 4", 9, "opening reuse"),
                ("OPENMATRIX 0 5", -1, "opening reuse"),
                ("MATRIX 0 4", 4, "inventory mismatch"),
                ("LINEAR 0 4", 4, "inventory mismatch"),
                ("ROUTE 0 4", -2, "step receive delta"),
                ("ROUTE 0 5", -2, "step receive delta"),
                ("COST 0", -1, "total receive delta"),
                ("COST 0", -2, "work count")]:
            with self.subTest(tag=tag, column=column):
                trial = deepcopy(self.cases["trial-n4-r4-t2"])
                lines = trial["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(lines) if s.startswith(tag+" "))
                fields = lines[j].split()
                if column == -1 and tag.startswith("CLOSEMATRIX"):
                    fields[column] = f"{int(fields[column], 16)^1:064x}"
                else:
                    fields[column] = str(int(fields[column])+1)
                lines[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, why):
                    audit(old, trial)
        trial = deepcopy(self.cases["trial-n4-r4-t2"])
        lines = trial["ranks"][0]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("CLOSEMATRIX 0 8 ")))
        with self.assertRaisesRegex(ValueError, "CLOSEMATRIX clock"):
            audit(old, trial)


if __name__ == "__main__":
    unittest.main()
