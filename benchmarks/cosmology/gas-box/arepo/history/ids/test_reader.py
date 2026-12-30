"""Synthetic pair tests, one method per REANA workflow."""
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from reader import audit, order, read_tracked


class Companion(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.initial = Path(temp.name) / "a-0.0156.bin"
        self.path = self.initial.with_name("restart.bin")
        self.ids = self.path.with_suffix(".bin.ids")
        for path, step, rows in [(self.initial, 0, (3, 4)), (self.path, 64, (4, 3))]:
            header = struct.pack("<6d", 1/64 + step/1000, step, 0, 0, 2, 2)
            records = [struct.pack("<7d", 1, i, 2, 3, 4, 5, -i) for i in rows]
            path.write_bytes(header + bytes(32*8) + b"".join(records))
        self.header = struct.pack("<8sQ32s32s", b"DXID0001", 2,
                                  sha256(self.initial.read_bytes()).digest(),
                                  sha256(self.path.read_bytes()).digest())
        self.packet = self.header + struct.pack("<II", 4, 3)
        self.sign(self.packet)

    def sign(self, packet):
        self.ids.write_bytes(packet + sha256(packet).digest())

    def test_pair(self):
        state = read_tracked(self.path)
        dark = state["dark"]
        self.assertEqual(dark["ids"].tolist(), [4, 3])
        rows = order(dark["ids"], 3)
        self.assertEqual(dark["place"][rows, 0].tolist(), [3, 4])
        self.assertEqual(dark["velocity"][rows, 2].tolist(), [-3, -4])
        self.assertEqual(audit(self.path)["changed_rows"], 2)

    def test_reject(self):
        packet = self.ids.read_bytes()
        self.ids.unlink()
        with self.assertRaises(FileNotFoundError):
            read_tracked(self.path)
        for data in [b"", packet[:-1], packet+b"!", packet[:-1]+bytes([packet[-1] ^ 1])]:
            self.ids.write_bytes(data)
            with self.assertRaises(ValueError):
                read_tracked(self.path)
        for data in [b"!" + self.packet[1:], self.header + struct.pack("<II", 3, 3),
                     self.header + struct.pack("<II", 5, 3)]:
            self.sign(data)
            with self.assertRaises(ValueError):
                read_tracked(self.path)
        self.sign(self.packet)
        for file in [self.initial, self.path]:
            raw = file.read_bytes()
            file.write_bytes(raw[:-1]+bytes([raw[-1] ^ 1]))
            with self.assertRaises(ValueError):
                read_tracked(self.path)
            file.write_bytes(raw)


if __name__ == "__main__":
    unittest.main()
