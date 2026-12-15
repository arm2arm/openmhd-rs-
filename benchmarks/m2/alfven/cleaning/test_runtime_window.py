"""Clock, stage order and checkpoint-link controls for the arithmetic comparison."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from runtime_window import run, scan


def fixture(number=1):
    label = "-" if number == 1 else "a"*64
    lines = [b"SNAPSHOT 0 512 1536 0\n", f"EVENT_WINDOW_BEGIN {number} {label}\n".encode(),
             b"CLOCK 20 1048576\n"]
    for i in range(256):
        lines.extend([f"EVENT_STEP 1 1 256 20 1048576 {i*4096} {(i+1)*4096}\n".encode(),
                      b"EVENT_STAGE predictor 1\n", b"EVENT_STAGE corrector 1\n",
                      b"EVENT_EXCHANGE 3 4\n", f"SNAPSHOT {i+1} 512\n".encode()])
    lines.extend([b"EVENT_WINDOW_END 256 1048576\n",
                  f"EVENT_CHECKPOINT {number} 82500 {'e'*64}\n".encode()])
    return lines


class RuntimeChecks(unittest.TestCase):
    def test_hash_covers_every_byte(self):
        for number, parent in [(1, "-"), (2, "a"*64)]:
            lines = fixture(number)
            result = scan(lines, number, parent, "e"*64)
            self.assertEqual(result["raw"], hashlib.sha256(b"".join(lines)).hexdigest())
            self.assertEqual(result["bytes"], sum(map(len, lines)))
            self.assertEqual(result["intervals"], 256)
            self.assertEqual(result["snapshots"], 257)
            lines[6] += b" "
            self.assertNotEqual(scan(lines, number, parent, "e"*64)["raw"], result["raw"])

    def test_truncation_duplicate_and_wrong_clock(self):
        base = fixture()
        for index in [0, 1, 2, 3, 4, 5, 7, -2, -1]:
            for n in [0, 2]:
                lines = base.copy()
                k = index % len(lines)
                lines[k:k+1] = [lines[k]]*n
                with self.subTest(index=index, n=n), self.assertRaises(ValueError):
                    scan(lines, 1, "-", "e"*64)
        for k, old, new in [(2, b"20", b"19"), (3, b" 0 ", b" 1 "), (4, b"predictor", b"corrector"),
                            (7, b"512", b"511"), (-2, b"256", b"255"), (-1, b"82500", b"82499")]:
            lines = base.copy()
            lines[k] = lines[k].replace(old, new)
            with self.assertRaises(ValueError):
                scan(lines, 1, "-", "e"*64)

    def test_wrong_links_and_extra_records(self):
        lines = fixture(2)
        for window, start, end in [(1, "-", "e"*64), (2, "-", "e"*64), (2, "b"*64, "e"*64),
                                   (2, "a"*64, "d"*64)]:
            with self.assertRaises(ValueError):
                scan(lines, window, start, end)
        with self.assertRaises(ValueError):
            scan(lines + [b"more\n"], 2, "a"*64, "e"*64)

    def test_fail_before_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"driver"
            path.write_bytes(b"fixture")
            dest = path.parent/"dest"
            for args in [dict(parent=path), dict(parent_sha="e"*64), {}]:
                with self.assertRaises(ValueError):
                    run(path, "c"*64, path, "standing-2", dest, **args)
                self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
