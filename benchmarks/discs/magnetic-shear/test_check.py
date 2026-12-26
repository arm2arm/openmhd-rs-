"""Negative controls for the registered magnetic shearing-box verdict."""
import unittest
from pathlib import Path

from check import evaluate

FOLDER = Path(__file__).with_name("rows")
CASES = (FOLDER / "cases.txt").read_text()
FILES = (FOLDER / "checkpoints.sha256").read_text()
CROSS = (FOLDER / "crossing.txt").read_text()


def replace_column(key, column, value):
    rows = CASES.splitlines()
    index, = [i for i, line in enumerate(rows) if line.startswith(f"END {key} ")]
    words = rows[index].split()
    words[column] = value
    rows[index] = " ".join(words)
    return "\n".join(rows)


class Controls(unittest.TestCase):
    def passes(self, cases, files=FILES, cross=CROSS):
        waves, checks = evaluate(cases, files, cross)
        return all(row[-1] == "pass" for row in waves + checks)

    def test_complete(self):
        self.assertTrue(self.passes(CASES))

    def test_corrupt_or_unfinished(self):
        first, rest = CASES.split("\n", 1)
        for data in (rest, CASES + "\n" + first, replace_column("three 8", 3, "95"),
                     replace_column("epicycle 16", 4, "nan"), replace_column("alfven 16", 4, "-0.1"),
                     replace_column("entropy 32", -1, "incomplete")):
            with self.assertRaises(ValueError):
                evaluate(data, FILES, CROSS)

    def test_all_limits_matter(self):
        for key, column, value in [
            ("entropy 16", 6, "0"), ("entropy 32", 7, "-1"),
            *(("winding 32", col, "-0.1") for col in range(8, 13)),
            ("alfven 16", 13, "1e-8"), ("epicycle 16", 14, "1e-8"),
            ("winding 16", 4, "0.01"), ("winding 16", 5, "1e-8"),
            ("winding 16", 16, "0.029296875"), ("epicycle 64", 5, "0.01"),
            ("entropy 32", 4, "0.2"), ("alfven 64", 4, "0.03"),
            ("alfven 64", 5, "0.0029"),  # decreasing, but below order 1.7
            ("three 32", 4, "0.07"), ("three 32", 5, "0.08"),
            ("three 32", 15, "5.1e-7"), ("three 16", 15, "0"),
        ]:
            with self.subTest(key=key, column=column):
                self.assertFalse(self.passes(replace_column(key, column, value)))

    def test_layouts(self):
        with self.assertRaises(ValueError):
            evaluate(CASES, FILES.split("\n", 1)[1], CROSS)
        bad = ("0" if FILES[0] != "0" else "1") + FILES[1:]
        self.assertFalse(self.passes(CASES, bad))

    def test_crossing(self):
        first, rest = CROSS.split("\n", 1)
        with self.assertRaises(ValueError):
            evaluate(CASES, FILES, rest)
        for column in (2, 3, 4, 5):
            words = first.split()
            words[column] = "0.001"
            self.assertFalse(self.passes(CASES, cross=" ".join(words) + "\n" + rest))


if __name__ == "__main__":
    unittest.main()
