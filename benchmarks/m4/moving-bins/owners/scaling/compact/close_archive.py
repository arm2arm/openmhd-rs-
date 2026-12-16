"""Shared identity, serial, native and cross-build checks for mixed Lloyd comparisons."""
from dataclasses import dataclass
import gzip
import hashlib
import json
import math
from pathlib import Path

import compare_checkpoints as images
from plane_rows import without_timing

ROOT = Path(__file__).resolve().parents[6] / "tests/reference"
PAIRS = [(4, 3, 2), (4, 4, 2), (4, 8, 1), (8, 4, 2), (8, 8, 1)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rows(record, field, kind):
    return [s.split() for s in record[field] if s.startswith(kind+" ")]


@dataclass(frozen=True)
class Archive:
    folder: Path
    binary: str
    receipt_sha: str

    def load(self):
        raw = gzip.decompress((self.folder / "reana.json.gz").read_bytes())
        if sha(raw) != self.receipt_sha:
            raise ValueError(f"unrecognized receipts in {self.folder.name}")
        return json.loads(raw)

    def native(self, doc):
        raw = gzip.decompress((self.folder / (doc["checkpoint"]+".bin.gz")).read_bytes())
        if sha(raw) != doc["checkpoint"]:
            raise ValueError("unrecognized checkpoint")
        return raw


class OwnerComparison:
    """A unittest mixin. Each campaign supplies independent source and archive pins."""
    current: Archive
    previous: Archive
    source: str
    runner: str
    runner_name: str
    fault_binary: str

    @classmethod
    def setUpClass(cls):
        archive = cls.current.load()
        cls.cases = archive["cases"]
        cls.builds = archive["builds"]
        cls.earlier = cls.previous.load()["cases"]

    def test_build_and_case_identity(self):
        self.assertEqual(sha((self.current.folder / self.runner_name).read_bytes()), self.runner)
        self.assertEqual(self.builds["mpi"]["moving-owners-mpi"], self.current.binary)
        self.assertEqual(self.builds["mpi"]["moving-face-faults"], self.fault_binary)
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
            self.assertEqual((c["source"], c["runner"], c["wave"]), (self.source, self.runner, False))
            self.assertEqual(c["binary"], self.fault_binary if c["mode"] == "fault" else self.current.binary)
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
                native = self.current.native(doc)
                self.assertEqual(sha(native), doc["checkpoint"])
                images.survey(native, self.current.binary)
                reference = self.cases[f"serial-n{side}-r1-t1"]
                offset = 2 if mode == "restart" else 0
                end = 2 if mode == "prefix" else 16
                if end == 16:
                    self.assertEqual(native, self.current.native(reference))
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
                        # Include the checkpoint digest for every pending tick.
                        self.assertEqual(a[8:], b[8:])
                        self.assertRegex(a[19], "^[0-9a-f]{64}$")
                        self.assertEqual(float(a[8]), (t+offset)*2.**(-23 if side == 4 else -27))
                        self.assertTrue(all(math.isfinite(float(z)) for z in a[8:-1]))
                        self.assertGreater(min(map(float, a[14:16])), 0)
                        for value, bound in zip(a[16:19], (1e-12, 1e-10, 1e-9), strict=True):
                            self.assertTrue(0 <= float(value) <= bound)

    def history_pairs(self):
        for n, r, w in PAIRS:
            yield f"trial-n{n}-r{r}-t{w}", f"prior-n{n}-r{r}-t{w}"

    def history_record(self, label):
        return without_timing(self.cases[label])

    def test_earlier_mpich_states(self):
        for label, size in [("serial-n4-r1-t1", 11214), ("prefix-n4-r2-t1", 180598),
                            ("serial-n8-r1-t1", 86478)]:
            old = self.previous.native(self.earlier[label])
            new = self.current.native(self.cases[label])
            self.assertEqual(images.compare(old, new, self.previous.binary,
                                            self.current.binary), size)
        # Compare all diagnostics including projection fingerprints, prediction
        # peaks, deliveries and charged bytes after checking both build identities.
        for old_label, new_label in self.history_pairs():
            old = without_timing(self.earlier[old_label])
            new = self.history_record(new_label)
            old["case"] = new["case"]
            images.histories(old, new)
