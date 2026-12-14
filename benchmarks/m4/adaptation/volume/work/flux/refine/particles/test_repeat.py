"""Ensure the comparison accepts only the build-specific final digest difference."""
import unittest

from repeat import compare_builds, digest


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.body = b"WAVE control\nRESUME\nSAMPLE 0\n"
        self.old = self.body+b"MATCH "+b"a"*64+b"\n"
        self.new = self.body+b"MATCH "+b"b"*64+b"\n"

    def test_record_both_builds(self):
        info = compare_builds(self.old, self.new, self.new)
        self.assertEqual(info["physical"], digest(self.body))
        self.assertEqual(info["prior_native"], "a"*64)
        self.assertEqual(info["current_native"], "b"*64)

    def test_physical_change(self):
        damaged = self.new.replace(b"SAMPLE 0", b"SAMPLE 1")
        with self.assertRaisesRegex(ValueError, "physical trace"):
            compare_builds(self.old, damaged, damaged)

    def test_same_build_requires_native_identity(self):
        with self.assertRaisesRegex(ValueError, "same-build"):
            compare_builds(self.old, self.old, self.new)

    def test_false_or_malformed_match(self):
        for raw in (self.old, self.new[:-1], self.new[:-2]+b"\n", self.new+b"\n",
                    self.new+b"MATCH "+b"a"*64+b"\n", self.new.replace(b"b", b"Z")):
            with self.subTest(raw=raw[-5:]), self.assertRaises(ValueError):
                compare_builds(self.old, raw, raw)


if __name__ == "__main__":
    unittest.main()
