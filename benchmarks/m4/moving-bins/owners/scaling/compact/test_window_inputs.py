"""Independently replay the two builds without changing either checkpoint."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints as images
from compact_run import require, sha
from owner_histories import check_histories
from test_field_mean import cases
import test_owner_rollback as baseline

SOURCE = "d2b75a42fda2212d26b8c1c60a55fcd11b1e7376"
BINARY = "f72299cc27b9fd98caca104d61c1f9915e076f2a5625914666c8a6324c2ead1a"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_window_inputs").resolve() / SOURCE[:10]


def image(doc):
    key = doc["checkpoint"]
    raw = gzip.decompress((DATA/(key+".bin.gz")).read_bytes())
    require(hashlib.sha256(raw).hexdigest() == key, "image digest")
    return raw


def replay(old, new):
    matrix = cases()
    baseline.audit(old)
    check_histories(new, matrix, SOURCE, BINARY, baseline.RUNNER)
    keys = set()
    for name, mode, side, _, _, _ in matrix:
        a, b = old[name], new[name]
        # The case pins include source, executable and restart digest.
        # Each was checked with the serial reference from the same build.
        fields = ("mode", "side", "ranks", "workers", "wave")
        new_case = {k: b["case"][k] for k in fields}
        require(new_case == {k: a["case"][k] for k in fields}, "case shape")
        images.histories(dict(a, case=new_case), dict(b, case=new_case))
        first, second = image(a), image(b)
        count = images.compare(first, second, baseline.BINARY, BINARY)
        require(len(first) == len(second) == count+128, "uncompared bytes")
        require(count == (180598 if mode == "prefix" else {4: 11214, 8: 86481, 16: 688594}[side]),
                "unexpected decoded size")
        keys.update((a["checkpoint"], b["checkpoint"]))
    require(len(keys) == 8 and {p.name for p in DATA.glob("*.bin.gz")} ==
            {key+".bin.gz" for key in keys}, "checkpoint inventory")


class WindowState(unittest.TestCase):
    def setUp(self):
        old = baseline.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "9d50f5c1951d5ff38f703b24ad9ee3b2e388ceca754f064d5d2946936a03bb2d")
        self.assertEqual(sha(new), "cea356d3484658eecdd295a4e4fd796db7e7365a2ff593a8f86be125fcb333d3")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_images(self):
        replay(self.old, self.new)

    def test_reject_swapped_executables(self):
        tag = "serial-n8-r1-t1"
        with self.assertRaisesRegex(ValueError, "executable digest"):
            images.compare(image(self.old[tag]), image(self.new[tag]), BINARY, baseline.BINARY)

    def test_reject_changed_witness_with_valid_seals(self):
        tag = "prefix-n4-r2-t1"
        data = bytearray(image(self.new[tag]))
        end = 40+images.word(data, 32)
        data[end-33] ^= 1
        data[end-32:end] = hashlib.sha256(data[40:end-32]).digest()
        data[-32:] = hashlib.sha256(data[:-32]).digest()
        with self.assertRaisesRegex(ValueError, "different method, state"):
            images.compare(image(self.old[tag]), bytes(data), baseline.BINARY, BINARY)

    def test_reject_changed_pending_with_valid_seal(self):
        tag = "prefix-n4-r2-t1"
        data = bytearray(image(self.new[tag]))
        data[-33] ^= 1
        data[-32:] = hashlib.sha256(data[:-32]).digest()
        with self.assertRaisesRegex(ValueError, "different method, state"):
            images.compare(image(self.old[tag]), bytes(data), baseline.BINARY, BINARY)

    def test_reject_corrupt_envelope(self):
        data = bytearray(image(self.new["serial-n4-r1-t1"]))
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            images.survey(bytes(data), BINARY)

    def test_migration_must_match_by_rank(self):
        row = self.new["trial-n4-r8-t1"]["ranks"][4]["trace"]
        fields = row[1].split()
        fields[7] = "0"
        row[1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "physical history changed"):
            replay(self.old, self.new)

    def test_window_work_must_match_by_rank(self):
        diag = self.new["trial-n4-r8-t1"]["ranks"][4]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("WINDOW "))
        row = diag[pos].split()
        row[8] = str(int(row[8])+1)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)

    def test_reject_wrong_traffic(self):
        diag = self.new["trial-n16-r8-t1"]["ranks"][5]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("COST "))
        row = diag[pos].split()
        row[5] = str(int(row[5])+8)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)


if __name__ == "__main__":
    unittest.main()
