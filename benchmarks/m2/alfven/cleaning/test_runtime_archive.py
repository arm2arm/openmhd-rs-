"""Negative receipt checks for both portability experiments."""
import unittest

from runtime_archive import audit, BUILDS, read, ROOT


def inputs():
    return (read(ROOT, "builds.json"), read(ROOT, "baseline.json"),
            {name: read(ROOT, name + ".json") for name in BUILDS},
            read(ROOT, "reference-difference.json"))


class TestArchive(unittest.TestCase):
    def test_registered_counts(self):
        outcome = audit(*inputs())
        self.assertEqual(outcome["portable-wave"], dict(misses=[], total_bytes=29160546))
        self.assertEqual(outcome["portable-norm"]["misses"], ["travelling-0"])

    def test_failed_first_trial_stays_failed(self):
        data = inputs()
        row = data[2]["portable-norm"]["travelling-0"]
        row["comparison"]["raw"] = row["result"]["raw"]
        row["identical"] = True
        with self.assertRaises(ValueError):
            audit(*data)

    def test_mixed_binary_damaged_stream_reused_frame_and_wrong_command(self):
        for key in ("binary", "catalog", "raw", "bytes", "args", "libc", "label"):
            data = inputs()
            row = data[2]["portable-wave"]["standing-0"]["comparison"]
            row[key] = row[key] + 1 if key == "bytes" else None
            if key == "raw":
                row[key] = "d"*64
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(*data)
        data = inputs()
        rows = data[2]["portable-wave"]
        rows["standing-0"]["workflow"] = rows["standing-2"]["workflow"]
        with self.assertRaises(ValueError):
            audit(*data)

    def test_missing_release_case_or_failed_workspace(self):
        data = inputs()
        del data[0]["portable-wave"]["release"]["cases"]["rigid_8_cubed_multiple_wraps"]
        with self.assertRaises(ValueError):
            audit(*data)
        data = inputs()
        data[0]["portable-wave"]["workspace"]["commands"][1]["status"] = 1
        with self.assertRaises(ValueError):
            audit(*data)


if __name__ == "__main__":
    unittest.main()
