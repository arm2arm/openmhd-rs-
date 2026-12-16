"""Replay the REANA magnetic closure tests and check their native files."""
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import unittest

from close_field import audit
from plane_rows import without_timing
import compare_checkpoints as images


SOURCE = "8667ab07f43f1a80504a065fcbe42fc3191649e1"
BINARY = "3d38c30228c785f40b959a885b16eb220564b30cc1df5af4e9339a8ffcadf898"
FAULT = "86d0d851e0ea3b64246d7b160f06d67056fb41f55ceebc0b7948a9aa11d2d848"
RUNNER = "081dc1b78fb458f2a1bff5c73fce818b38cd9e558d3b57906c6162a95acafdb3"
ARCHIVE = "e6e1872eb6496d053f873a83afee5b8980ec8633626da168c5a0c7b5338b491c"
ROOT = Path(__file__).resolve().parents[6] / "tests/reference"
DATA = ROOT / "m3_owner_close_field" / SOURCE[:10]
EARLIER = ROOT / "m3_owner_close_matrix/394f95f3ce"
PREVIOUS = "4c11ae4134a013c02a1e5142fd8b4c82caa4c2aa715554b5984a4a7361752a3d"
PRIOR_ARCHIVE = "0e12604a8188bd1b824d39ef69d4048905c3834ca4ade46eb3a53c548e10a2c2"
PAIRS = [(4, 3, 2), (4, 4, 2), (4, 8, 1), (8, 4, 2), (8, 8, 1)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_native(doc):
    return gzip.decompress((DATA / (doc["checkpoint"]+".bin.gz")).read_bytes())


def rows(record, field, kind):
    return [s.split() for s in record[field] if s.startswith(kind+" ")]


class CloseField(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = gzip.decompress((DATA / "reana.json.gz").read_bytes())
        if sha(raw) != ARCHIVE:
            raise ValueError("unrecognized receipts")
        archive = json.loads(raw)
        cls.cases = archive["cases"]
        cls.builds = archive["builds"]

    def test_build_and_case_identity(self):
        self.assertEqual(sha((DATA / "field_case.py.txt").read_bytes()), RUNNER)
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
            self.assertEqual((c["source"], c["runner"], c["wave"]), (SOURCE, RUNNER, False))
            self.assertEqual(c["binary"], FAULT if c["mode"] == "fault" else BINARY)
            self.assertRegex(doc["receipt"], "^[0-9a-f]{64}$")
            self.assertRegex(doc["workflow"], "^[0-9a-f]{64}$")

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
        raw = gzip.decompress((EARLIER / "reana.json.gz").read_bytes())
        self.assertEqual(sha(raw), PRIOR_ARCHIVE)
        earlier = json.loads(raw)["cases"]
        for label, size in [("serial-n4-r1-t1", 11214), ("prefix-n4-r2-t1", 180598),
                            ("serial-n8-r1-t1", 86478)]:
            key = earlier[label]["checkpoint"]
            old = gzip.decompress((EARLIER / (key+".bin.gz")).read_bytes())
            self.assertEqual(sha(old), key)
            new = read_native(self.cases[label])
            self.assertEqual(images.compare(old, new, PREVIOUS, BINARY), size)
        # Re-run the preceding build's restricted matrix path as the
        # dense-field control. Include every projection fingerprint,
        # prediction peak, delivered row count and charged byte.
        for n, r, w in PAIRS:
            old = without_timing(earlier[f"trial-n{n}-r{r}-t{w}"])
            new = without_timing(self.cases[f"prior-n{n}-r{r}-t{w}"])
            old["case"] = new["case"]
            images.histories(old, new)

    def test_field_pairs(self):
        # The preceding build's gas stencil and review union fix these
        # counts before the field is moved. Include the writer at closure.
        expected = {
            (4, 3): (192, 192, 22872),
            (4, 4): (256, 256, 34992),
            (4, 8): (512, 512, 88032),
            (8, 4): (1975, 1940, 246000),
            (8, 8): (3495, 3379, 505560),
        }

        def received(case):
            return sum(int(rows(rank, "diagnostics", "COST")[0][-1]) for rank in case["ranks"])

        for n, r, w in PAIRS:
            with self.subTest(side=n, ranks=r):
                prior, trial = [self.cases[f"{m}-n{n}-r{r}-t{w}"] for m in ("prior", "trial")]
                totals = audit(prior, trial)
                self.assertEqual(list(totals), [4, 8, 12, 16])
                close, opening, delta = expected[n, r]
                self.assertEqual(received(trial)-received(prior), delta)
                opens = [rows(rank, "diagnostics", "OPENROWS") for rank in trial["ranks"]]
                self.assertEqual([sum(int(x[5]) for x in group)
                                  for group in zip(*opens, strict=True)], [opening]*3)
                for group in totals.values():
                    produced, temporary, witness, kept = zip(*group, strict=True)
                    self.assertEqual(sum(produced), n**3)
                    self.assertEqual(kept, produced)
                    self.assertEqual(sum(witness), 2*n**3-produced[0])
                    self.assertEqual(sum(temporary), close)
                restored = [x for rank in trial["ranks"]
                            for x in rows(rank, "diagnostics", "RESTORED")]
                if n == 4 and r in (3, 8):
                    self.assertEqual([int(x[1]) for x in restored], list(range(r)))
                    pending, sent, got, moved = map(sum, zip(
                        *(list(map(int, x[2:])) for x in restored), strict=True))
                    self.assertEqual(pending, 32)
                    self.assertEqual(sent, got)
                    self.assertEqual(moved, 11 if r == 3 else 20)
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
                f"FIELDFAULTS {i} close opening gather rollback retry",
                f"MATRIXFAULTS {i} peak rollback retry",
                f"GASFAULTS {i} value echo digest rollback retry",
                f"WRITERFAULTS {i} order tick value missing clock rollback retry",
                f"LLOYDFAULTS {i} checksum missing owner generation receipt witness rollback retry"])

    def test_reject_inconsistent_receipts(self):
        old = self.cases["prior-n4-r4-t2"]
        for tag, column, why in [
                ("CLOSEFIELD 0 4", 3, "closing ownership"),
                ("CLOSEFIELD 0 4", 4, "closing ownership"),
                ("CLOSEFIELD 0 4", 5, "field storage"),
                ("CLOSEFIELD 0 4", 6, "field storage"),
                ("CLOSEFIELD 0 4", 7, "field storage"),
                ("FIELDCUT 0 4", 5, "closing delivery"),
                ("FIELDCUT 0 4", 6, "closing delivery"),
                ("FIELDCUT 0 5", 6, "opening delivery"),
                ("FIELDCUT 0 5", 7, "field fanout|unbalanced magnetic transfers"),
                ("OPENROWS 0 5", 5, "opening delivery"),
                ("CLOSEMATRIX 0 4", 8, "divergence, work or exchanges changed"),
                ("ROUTE 0 3", -2, "step receive delta"),
                ("ROUTE 0 4", -2, "step receive delta"),
                ("ROUTE 0 5", -2, "step receive delta"),
                ("COST 0", -1, "total receive delta"),
                ("COST 0", -2, "work count")]:
            with self.subTest(tag=tag, column=column):
                trial = deepcopy(self.cases["trial-n4-r4-t2"])
                lines = trial["ranks"][0]["diagnostics"]
                j = next(i for i, s in enumerate(lines) if s.startswith(tag+" "))
                fields = lines[j].split()
                fields[column] = str(int(fields[column])+1)
                lines[j] = " ".join(fields)
                with self.assertRaisesRegex(ValueError, why):
                    audit(old, trial)
        trial = deepcopy(self.cases["trial-n4-r4-t2"])
        lines = trial["ranks"][0]["diagnostics"]
        lines.remove(next(s for s in lines if s.startswith("CLOSEFIELD 0 8 ")))
        with self.assertRaisesRegex(ValueError, "CLOSEFIELD clock"):
            audit(old, trial)


if __name__ == "__main__":
    unittest.main()
