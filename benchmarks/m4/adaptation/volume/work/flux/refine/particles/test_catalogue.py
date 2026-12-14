"""Reject a mismatched release, invalid trace, or incorrect membership during archive reads."""
from collections import defaultdict
import csv
from pathlib import Path
import tempfile
import unittest
from io import BytesIO
import tarfile

from catalogue import summary, verify_trace, verify_traces
from archive import summary as grid_summary
from repeat import compare_builds, digest


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.case = "fixed-linear-g8p8-sub2"
        self.key = self.case+"-1"
        body = f"WAVE {self.case} 1 0.00390625\nRESUME\nSAMPLE 0\n".encode()
        self.old = body+b"MATCH "+b"a"*64+b"\n"
        self.new = body+b"MATCH "+b"b"*64+b"\n"
        row = dict(case=self.case, level=1, trace=digest(self.new), digest="b"*64)
        self.record = dict(report=row, comparison=compare_builds(self.old, self.new, self.new))

    def test_csv_distinguishes_mesh_motion_from_work(self):
        row = dict(initial=defaultdict(float), totals=defaultdict(float, motion=-1.25e-6),
                   intervals=[dict(entropy=1e-5)], errors=dict(slab=0.), divergence=[[0.]*3])
        key = "drift-linear-g8p16-sub2-1"
        for raw in (grid_summary({key: row}), summary({key: {"report": row}})):
            reader = csv.DictReader(raw.decode("ascii").splitlines())
            self.assertEqual(len(reader.fieldnames), len(set(reader.fieldnames)))
            result, = reader
            self.assertEqual(result["mesh_motion"], "drift")
            self.assertEqual(float(result["motion"]), row["totals"]["motion"])

    def test_separate_native_digests(self):
        verify_trace(self.record, self.old, parent=True)
        verify_trace(self.record, self.new)
        for parent, wrong in ((True, self.new), (False, self.old)):
            with self.assertRaisesRegex(ValueError, "comparison digest"):
                verify_trace(self.record, wrong, parent=parent)

    def test_bound_prefix_even_if_full_checksums_are_replaced(self):
        damaged = self.old.replace(b"SAMPLE 0", b"SAMPLE 1")
        self.record["comparison"]["prior"] = digest(damaged)
        with self.assertRaisesRegex(ValueError, "physical trace"):
            verify_trace(self.record, damaged, parent=True)

    def test_native_digest_and_resume_marker(self):
        for bad in (self.new.replace(b"RESUME", b"SKIP"), self.new+b"MATCH "+b"b"*64+b"\n"):
            with self.assertRaises(ValueError):
                verify_trace(self.record, bad)
        self.record["report"]["digest"] = "a"*64
        with self.assertRaisesRegex(ValueError, "native restart"):
            verify_trace(self.record, self.new)

    def test_dense_has_no_parent(self):
        name = "fixed-linear-g8p8d16-sub2"
        raw = self.new.replace(self.case.encode(), name.encode())
        row = dict(case=name, level=1, trace=digest(raw), digest="b"*64)
        verify_trace(dict(report=row), raw)
        with self.assertRaisesRegex(ValueError, "no earlier dense release"):
            verify_trace(dict(report=row), raw, parent=True)

    def test_missing_duplicate_and_unregistered_members(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"test.tar.xz"
            for keys in ([], [self.key, self.key], [self.key+"-unregistered"], [self.key]):
                with self.subTest(keys=keys):
                    with tarfile.open(path, "w:xz") as out:
                        for key in keys:
                            member = tarfile.TarInfo(key+"/trace.txt")
                            member.size = len(self.new)
                            out.addfile(member, BytesIO(self.new))
                    args = path, digest(path.read_bytes()), {self.key: self.record}, False
                    if keys == [self.key]:
                        verify_traces(*args)
                    else:
                        with self.assertRaises(ValueError):
                            verify_traces(*args)


if __name__ == "__main__":
    unittest.main()
