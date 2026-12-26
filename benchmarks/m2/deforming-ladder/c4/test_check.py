"""Negative controls for the C4 archive and decision."""

import contextlib
import gzip
import io
import tempfile
import unittest
from pathlib import Path

import check


class Replay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.intervals = self.directory / "intervals.tsv.gz"
        self.reports = self.directory / "evolved.txt"
        self.reports.write_bytes((check.HERE / self.reports.name).read_bytes())
        old = self.directory / "c3-intervals.tsv.gz"
        old.write_bytes((check.HERE / old.name).read_bytes())
        self.rows = gzip.decompress((check.HERE / self.intervals.name).read_bytes()).decode().splitlines()

    def write(self):
        self.intervals.write_bytes(gzip.compress(("\n".join(self.rows) + "\n").encode()))

    def change(self, row, key, value):
        fields = self.rows[row].split("\t")
        fields[self.rows[0].split("\t").index(key)] = value
        self.rows[row] = "\t".join(fields)
        self.write()

    def test_registered_matrix(self):
        self.write()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(check.main(self.directory))
        self.assertIn("C02: PASS", out.getvalue())
        self.assertIn("Raw RMS fails to fall on at least one operator in 8/12", out.getvalue())

    def test_missing_interval(self):
        self.rows.pop(2)
        self.write()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            check.read_rows(self.directory)

    def test_repeated_interval(self):
        self.rows.append(self.rows[1])
        self.write()
        with self.assertRaisesRegex(ValueError, "invalid interval"):
            check.read_rows(self.directory)

    def test_wrong_checkpoint(self):
        self.change(-1, "cell_ls_raw", "1")
        with self.assertRaisesRegex(ValueError, "divergence mismatch"):
            check.read_rows(self.directory)

    def test_restart_gap(self):
        self.change(3, "start", "42")
        with self.assertRaisesRegex(ValueError, "invalid restart"):
            check.read_rows(self.directory)

    def test_nonfinite(self):
        self.change(1, "budget", "nan")
        with self.assertRaisesRegex(ValueError, "nonfinite"):
            check.read_rows(self.directory)

    def test_missing_family(self):
        lines = self.reports.read_text().splitlines()
        self.reports.write_text("\n".join(lines[:-8]) + "\n")
        self.write()
        with self.assertRaisesRegex(ValueError, "incomplete field matrix"):
            check.read_rows(self.directory)

    def test_incomplete_checkpoint(self):
        lines = self.reports.read_text().splitlines()
        fields = lines[0].split()
        self.assertEqual(fields[0], "STORED")
        fields[2] = str(int(fields[2]) - 1)
        lines[0] = " ".join(fields)
        self.reports.write_text("\n".join(lines) + "\n")
        self.write()
        with self.assertRaisesRegex(ValueError, "invalid checkpoint"):
            check.read_rows(self.directory)

    def test_missing_divergence(self):
        lines = self.reports.read_text().splitlines()
        lines.remove(next(s for s in lines if s.startswith("PAIR ")))
        self.reports.write_text("\n".join(lines) + "\n")
        self.write()
        with self.assertRaisesRegex(ValueError, "missing pair"):
            check.read_rows(self.directory)

    def test_local_divergence_failure(self):
        self.write()
        lines = self.reports.read_text().splitlines()
        name = check.label(("standing", "regular", "fixed", 64))
        for i, line in enumerate(lines):
            fields = line.split()
            if fields[1:3] == [name, "cell_ls"]:
                fields[8 if fields[0] == "PAIR" else 3] = "1.01e-2"
                lines[i] = " ".join(fields)
        self.reports.write_text("\n".join(lines) + "\n")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(check.main(self.directory))
        self.assertIn("C4 all families: FAIL", out.getvalue())

    def test_budget_violation_between_endpoints(self):
        self.change(2, "budget", "1.1e-10")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(check.main(self.directory))
        self.assertIn("C4 all families: FAIL", out.getvalue())
        self.assertIn("C02: FAIL", out.getvalue())

    def test_bad_earlier_fixed_case_cannot_be_rescued(self):
        self.write()
        old = self.directory / "c3-intervals.tsv.gz"
        lines = gzip.decompress(old.read_bytes()).decode().splitlines()
        row = lines[1].split("\t")
        self.assertIn("-fixed-", row[0])
        row[lines[0].split("\t").index("pressure")] = "0"
        lines[1] = "\t".join(row)
        old.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(check.main(self.directory))
        self.assertIn("C3 fixed and rigid: FAIL", out.getvalue())
        self.assertIn("C02: FAIL", out.getvalue())


if __name__ == "__main__":
    unittest.main()
