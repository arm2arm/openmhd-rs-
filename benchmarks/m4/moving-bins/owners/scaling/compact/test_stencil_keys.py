"""Cross-build checks for ordered periodic stencil keys and owner changes."""
import gzip
import json
from pathlib import Path
import unittest

from compact_run import sha
import test_opening_support as control

SOURCE = "180852569b5b90ea1985ffe2b8202e05152147c9"
BINARY = "0d6d3bfd36144aaec8698cbadd15dc98ebd4c1f126d6b00fe728c596398690e2"
DATA = (Path(__file__).resolve().parent / "../../../../../../tests/reference/m3_stencil_keys").resolve() / SOURCE[:10]


class StencilKeys(unittest.TestCase):
    def setUp(self):
        old = control.DATA/"reana.json.gz"
        new = DATA/"reana.json.gz"
        self.assertEqual(sha(old), "106c66ce738b1e6a4ced19d0b0ff7819730685997f063a607840df9b7e6ff335")
        self.assertEqual(sha(new), "111b5b887b346bfdd71c366ea823802eef32d2c844638e593a97459f8d18b69d")
        self.old = json.loads(gzip.decompress(old.read_bytes()))
        self.new = json.loads(gzip.decompress(new.read_bytes()))

    def check_builds(self):
        control.compare_builds(self.old, self.new, control, SOURCE, BINARY, DATA)

    def test_histories_and_images(self):
        self.check_builds()

    def test_deleting_a_backup_is_detected(self):
        diag = self.new["trial-n16-r8-t1"]["ranks"][4]["diagnostics"]
        diag.remove(next(line for line in diag if line.startswith("BACKUP ")))
        with self.assertRaisesRegex(ValueError, "work or exchanges changed"):
            self.check_builds()

    def test_changed_migration_is_detected(self):
        trace = self.new["trial-n4-r3-t2"]["ranks"][1]["trace"]
        fields = trace[1].split()
        # A consistent local source/destination pair also changes global counts.
        fields[5] = str(int(fields[5])+1)
        fields[6] = str(int(fields[6])+1)
        trace[1] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "physical history changed"):
            self.check_builds()

    def test_missing_periodic_diagnostics(self):
        diag = self.new["trial-n8-r8-t1"]["ranks"][5]["diagnostics"]
        diag.remove(next(line for line in diag if line.startswith("DIVB ")))
        with self.assertRaisesRegex(ValueError, "divergence coverage"):
            self.check_builds()



class SlurmStencilKeys(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "89a1bcd7fb760a5a66c19386e83e519bdd9a3833576a93c6ef77013722ff2558")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def audit_pairs(self):
        # The same rollback option is active on both MPI builds. Each
        # executable uses its own native files and serial history.
        jobs = (4991, 4993, 4994)
        identity = dict(
            side=16, source=SOURCE, before_source=control.SOURCE,
            binary="98cb5a101e842c06a132e25e42942a965700bdb4c1d440596e1d8a8e01166d7c",
            before="2230478a91e3638ce0d549e20accd501b68d0b422b4f4c0fb6c724a739ed4d92",
            # Independent driver revision 30605ceeb52dfdfdf6d25f0187e3b36db3f9306a.
            runner="3c80c3df1b16761ef8ddfafcb58aaf7260389a92930af337fc17bc39f00c2f5f",
            comparator="88e8b0baee6b169b90c783c97200c0b0c77c53f4bf3236b0e3314858de3405c6",
            backup_witness="7946bf82702b6dc84248e31da60b615ed078a8adcb12aba067a5a5d375d42eb8",
            gas_witness="b486cdb9fbf1e78f720c1d61fe4f38b6fa1157504e73e2340f920ead62d1ce72",
            witness=control.previous.scaling.ROWS, reference_code=control.previous.scaling.SCIENCE, affinity=control.previous.scaling.AFFINITY,
            toolchain=self.reports[0]["toolchain"],
        )
        files = dict(control="920612aef730cb51d265e0dd140c0c19d65043c9e02c8e07a6839e68c0963a9c",
                     trial="aebe0e69a52af1ef75f761ef579ea32647b469d8cec116c87fcbb76a6785f11f")
        control.previous.check_window_pairs(self.reports, jobs, identity, files)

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
