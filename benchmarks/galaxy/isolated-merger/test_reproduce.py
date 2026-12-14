"""Exercise the portable isolated-merger verifier without evolving a system."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from reproduce import FRAME_BYTES, evolve, reference, verify


def snapshot(step):
    body = struct.pack("<QQd", step, 2, step * 2.0).ljust(FRAME_BYTES - 32, b"\0")
    return body + hashlib.sha256(body).digest()


class ReproductionTests(unittest.TestCase):
    def test_published_sequence(self):
        digests = reference()
        self.assertEqual(len(set(digests)), 501)
        for digest in digests:
            self.assertRegex(digest, r"^[0-9a-f]{64}$")

    def test_checks_seal_and_published_identity(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            path = folder / "frame-000000.bin"
            data = snapshot(0)
            hashes = [data[-32:].hex()]
            path.write_bytes(data)
            verify(folder, 0, 0, hashes)
            with self.assertRaisesRegex(ValueError, "differs from the published"):
                verify(folder, 0, 0, ["0" * 64])
            path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "corrupt"):
                verify(folder, 0, 0, hashes)
            path.write_bytes(snapshot(10))
            with self.assertRaisesRegex(ValueError, "step"):
                verify(folder, 0, 0, hashes)

    def test_missing_and_unexpected_frames(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            with self.assertRaisesRegex(ValueError, "exactly 1"):
                verify(folder, 0, 0, [])
            (folder / "frame-000000.bin").touch()
            (folder / "frame-000010.bin").touch()
            with self.assertRaisesRegex(ValueError, "exactly 1"):
                verify(folder, 0, 0, [])

    @patch("reproduce.subprocess.run")
    def test_fixed_rank_count_and_continuation(self, run):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            evolve(path / "first", "pair", 48, False, 6000)
            self.assertEqual(run.call_args.args[0],
                             ["mpiexec", "-n", "2", "pair", "48", "2", "6000", "2", "10", "0.4"])
            parent = path / "first/frame-003850.bin"
            evolve(path / "rest", "pair", 24, True, 5000, parent)
            args = run.call_args.args[0]
            self.assertIn("--ntasks=2", args)
            self.assertIn("--cpus-per-task=24", args)
            self.assertEqual(args[-9:], ["pair", "24", "2", "5000", "2", "10", "0.4",
                                         "--follow-remnant", str(parent)])
            self.assertTrue(run.call_args.kwargs["check"])


if __name__ == "__main__":
    unittest.main()
