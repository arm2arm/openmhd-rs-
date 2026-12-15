"""Audit mixed-window histories and native files after trimming the opening epoch."""
import gzip
import hashlib
import json
from pathlib import Path
import unittest

import compare_checkpoints as images
from compact_run import require, sha
from owner_histories import check_histories
from test_field_mean import cases
import test_window_inputs as previous

SOURCE = "9c38322f369ac3f73cc1a536cb5ff03ce8d4d0b6"
BINARY = "de1a4a72b4921538a89f913d08e29f933cf5cdb968b5f7324408ca7953c75258"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_opening_support").resolve() / SOURCE[:10]


def replay(old, new):
    compare_builds(old, new, previous, SOURCE, BINARY, DATA)


def compare_builds(old, new, control, source, binary, data):
    """Both builds must reproduce their own serial files and each other's physics."""
    matrix = cases()
    check_histories(old, matrix, control.SOURCE, control.BINARY, previous.baseline.RUNNER)
    check_histories(new, matrix, source, binary, previous.baseline.RUNNER)
    keys = set()
    for name, mode, side, _, _, _ in matrix:
        left, right = old[name], new[name]
        # Compare the mode and topology separately from the already
        # validated per-build executable, source and restart digests.
        def shape(doc):
            case = {k: doc["case"][k] for k in ("mode", "side", "ranks", "workers", "wave")}
            return dict(doc, case=case)
        images.histories(shape(left), shape(right))
        key = right["checkpoint"]
        def read(root, digest):
            payload = gzip.decompress((root/(digest+".bin.gz")).read_bytes())
            require(hashlib.sha256(payload).hexdigest() == digest, "image digest")
            return payload
        raw = read(data, key)
        prior = read(control.DATA, left["checkpoint"])
        count = images.compare(prior, raw, control.BINARY, binary)
        require(len(raw) == len(prior) == count+128, "uncompared bytes")
        require(count == (180598 if mode == "prefix" else {4: 11214, 8: 86481, 16: 688594}[side]),
                "unexpected decoded size")
        keys.add(key)
    require(len(keys) == 4 and {p.name for p in data.glob("*.bin.gz")} ==
            {key+".bin.gz" for key in keys}, "checkpoint inventory")


class OpeningSupport(unittest.TestCase):
    def setUp(self):
        old = previous.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "cea356d3484658eecdd295a4e4fd796db7e7365a2ff593a8f86be125fcb333d3")
        self.assertEqual(sha(new), "106c66ce738b1e6a4ced19d0b0ff7819730685997f063a607840df9b7e6ff335")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def test_histories_and_images(self):
        replay(self.old, self.new)

    def test_reject_changed_stencil_work(self):
        diag = self.new["trial-n16-r8-t1"]["ranks"][4]["diagnostics"]
        pos = next(i for i, line in enumerate(diag) if line.startswith("COST "))
        row = diag[pos].split()
        row[4] = str(int(row[4])+1)
        diag[pos] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            replay(self.old, self.new)

    def test_reject_changed_divergence(self):
        diag = self.new["trial-n8-r4-t2"]["ranks"][0]["diagnostics"]
        diag.remove(next(line for line in diag if line.startswith("DIVB ")))
        with self.assertRaisesRegex(ValueError, "divergence coverage"):
            replay(self.old, self.new)

    def test_reject_cross_build_restart(self):
        name = "restart-n4-r4-t2"
        self.new[name]["case"]["parent"] = self.old[name]["case"]["parent"]
        with self.assertRaisesRegex(ValueError, "restart parent"):
            replay(self.old, self.new)


if __name__ == "__main__":
    unittest.main()
