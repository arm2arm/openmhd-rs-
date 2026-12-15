"""Exercise envelope and stream checks without a solver or NumPy."""
import hashlib
import io
import struct
import unittest

from replay import BINARY, SOURCE, comparison_digest, sha, stream_hashes


def seal(data):
    return data + hashlib.sha256(data).digest()


def envelope(source, binary):
    header = b"OPENMHD-RESTART\0" + struct.pack("<QQ", 0x4d3243330000000e, 82500 - 64)
    prefix = header + bytes(24) + struct.pack("<Q32sQ32s", 32, source, 32, binary)
    return seal(prefix + bytes(82500 - len(prefix) - 32))


class ReplayTests(unittest.TestCase):
    def test_only_build_identity_may_change(self):
        old = envelope(bytes.fromhex(SOURCE), bytes.fromhex(BINARY))
        new = envelope(b"s"*32, b"x"*32)
        self.assertNotEqual(sha(new), sha(old))
        self.assertEqual(comparison_digest(new, old), sha(old))
        for pos in (32, 55, 136, 172, 350, 32004, 82467):
            changed = bytearray(new[:-32])
            changed[pos] ^= 1
            self.assertNotEqual(comparison_digest(seal(bytes(changed)), old), sha(old))
        for bad in (new[:-1], new + b"0", new[:-32] + bytes(32),
                    seal(new[:56] + bytes(8) + new[64:-32])):
            with self.assertRaises(ValueError):
                comparison_digest(bad, old)
        with self.assertRaises(ValueError):
            comparison_digest(new, new)

    def test_only_two_verified_links_may_change(self):
        case = dict(parent="a"*64, checkpoint="b"*64)
        parent, end = "c"*64, "d"*64

        def stream(p, e):
            return (f"EVENT_WINDOW_BEGIN 36 {p}\nCELL {parent}\n"
                    f"EVENT_CHECKPOINT 36 82500 {e}\n").encode()

        body = stream(parent, end)
        expected = sha(stream(case["parent"], case["checkpoint"]))
        self.assertEqual(stream_hashes(io.BytesIO(body), case, parent, end), (sha(body), expected))
        for number in (1, 37, 127, 128):
            expected_stream = body.replace(b" 36 ", f" {number} ".encode())
            numbered = dict(case, window=number)
            digest = sha(stream(case["parent"], case["checkpoint"]).replace(
                b" 36 ", f" {number} ".encode()))
            self.assertEqual(stream_hashes(io.BytesIO(expected_stream), numbered, parent, end),
                             (sha(expected_stream), digest))
            with self.assertRaises(ValueError):
                stream_hashes(io.BytesIO(body), numbered, parent, end)
        for value in (0, -1, 129, True, 36., "36"):
            with self.assertRaises(ValueError):
                stream_hashes(io.BytesIO(body), dict(case, window=value), parent, end)
        _, changed = stream_hashes(io.BytesIO(body.replace(b"CELL", b"cell")), case, parent, end)
        self.assertNotEqual(changed, expected)
        for bad in (b"", body * 2, stream(end, parent), body.replace(b" 36 ", b" 35 "),
                    body.split(b"CELL")[0], body.replace(b"82500", b"82000")):
            with self.assertRaises(ValueError):
                stream_hashes(io.BytesIO(bad), case, parent, end)


if __name__ == "__main__":
    unittest.main()
