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


def compare_builds(old, new, control, source, binary, data, *, runner=previous.baseline.RUNNER,
                   control_runner=previous.baseline.RUNNER):
    """Both builds must reproduce their own serial files and each other's physics."""
    matrix = cases()
    check_histories(old, matrix, control.SOURCE, control.BINARY, control_runner)
    check_histories(new, matrix, source, binary, runner)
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



class SlurmOpeningSupport(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "c21f07ec0f9a1e460e2dfdb3012adc0628009e45ada43dca6897be1201a37b4f")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (4978, 4989, 4990)
        identity = dict(
            side=16, source=SOURCE, before_source=previous.SOURCE,
            binary="2230478a91e3638ce0d549e20accd501b68d0b422b4f4c0fb6c724a739ed4d92",
            before="3d838a0619f57d0cc76782716680adab9e97f03c8c59c2537bc7cbd2bda6a885",
            # Independent driver revision 1b8f9e31ec6e17a07d82d2ae18d804d35becd117.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=previous.scaling.ROWS, reference_code=previous.scaling.SCIENCE, affinity=previous.scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="19700fdbd2960e9656b09fe360a707d4647205e77dd405b25db6fda2b392c3a1",
                     trial="920612aef730cb51d265e0dd140c0c19d65043c9e02c8e07a6839e68c0963a9c")
        previous.check_window_pairs(self.reports, jobs, identity, files)

    def test_six_pairs(self):
        self.audit_pairs()

    def test_wrong_parent_build(self):
        self.reports[2]["before_source"] = SOURCE
        with self.assertRaisesRegex(ValueError, "runner or build"):
            self.audit_pairs()

    def test_wrong_serial_reference(self):
        self.reports[2]["reference"] = self.reports[1]["job"]
        with self.assertRaisesRegex(ValueError, "reference job"):
            self.audit_pairs()


if __name__ == "__main__":
    unittest.main()
