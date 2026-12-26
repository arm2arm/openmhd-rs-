"""Exercise the release checks against broken exports and incomplete case records."""
from hashlib import sha1, sha256
from io import BytesIO
from collections import Counter
import gzip
from pathlib import Path
import shutil
import sys
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/m5"))
import report
import verify_export
import audit_payloads


def archive(*names):
    stream = BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = 3
            tar.addfile(info, BytesIO(b"MIT"))
    stream.seek(0)
    return stream


class Release(unittest.TestCase):
    def test_nested_executable(self):
        self.assertEqual(len(verify_export.exclusions()), 44)
        stream = BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            program = gzip.compress(b"\x7fELF" + bytes(100))
            entry = tarfile.TarInfo("receipt/compressed")
            entry.size = len(program)
            tar.addfile(entry, BytesIO(program))
        stream.seek(0)
        with self.assertRaisesRegex(ValueError, "executable"):
            audit_payloads.scan("data", stream, Counter())

    def test_exact_export(self):
        oid = sha1(b"blob 3\0MIT").hexdigest()
        tree = {"LICENSE": (False, oid)}
        pins = {"LICENSE": sha256(b"MIT").hexdigest()}
        run = verify_export.verify
        self.assertEqual(run(archive("LICENSE"), tree, pins)["bytes"], 3)
        for names in ((), ("LICENSE", "LICENSE"), ("LICENSE", "extra")):
            with self.assertRaises(ValueError):
                run(archive(*names), tree, pins)
        for changed in ((True, oid), (False, "0" * 40)):
            with self.assertRaises(ValueError):
                run(archive("LICENSE"), {"LICENSE": changed}, pins)
        with self.assertRaises(ValueError):
            run(archive("LICENSE"), tree, {"LICENSE": "0" * 64})

    def test_notice_coverage(self):
        pins = dict(line.split("  ", 1)[::-1] for line in
                    (verify_export.HERE / "notices.sha256").read_text().splitlines())
        self.assertEqual(len(pins), 104)
        for path in ("LICENSE", "THIRD_PARTY.md", "CITATION.cff",
                     "tests/reference/external_mhd/ATHENA_LICENSE.txt",
                     "docs/licenses/cargo-inventory.tsv"):
            self.assertIn(path, pins)
        # Later releases can change the lockfiles. The tag audit pins the
        # reviewed contents, while ordinary CI checks current lock membership.
        self.assertTrue(all((ROOT / path).is_file() for path in pins))

    def test_missing_and_changed_endpoint(self):
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place)
            for name in report.read(report.DRIFT / "outcome.json")["evidence_sha256"]:
                shutil.copyfile(report.DRIFT / name, folder / name)
            shutil.copyfile(report.DRIFT / "outcome.json", folder / "outcome.json")
            self.assertTrue(report.drift(folder)[1]["passed"])
            path = folder / "blast-n64-fixed.json.gz"
            path.write_bytes(path.read_bytes() + b"\0")
            with self.assertRaises(ValueError):
                report.drift(folder)
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                report.drift(folder)


if __name__ == "__main__":
    unittest.main()
