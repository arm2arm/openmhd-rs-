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


if __name__ == "__main__":
    unittest.main()
