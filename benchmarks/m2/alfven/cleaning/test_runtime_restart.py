"""Exercise restart metadata, both clocks, failure flags and complete input coverage."""

import gzip
from hashlib import sha256
import unittest

from runtime_restart import audit, load, sha


class Restarts(unittest.TestCase):
    def setUp(self):
        self.record, self.packets = load()
        self.frame = self.record["frames"]["standing-2"]

    def reject(self, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            audit(self.record, self.packets)

    def test_population(self):
        self.assertEqual(audit(self.record, self.packets),
                         dict(frames=2, intervals=519, bytes_per_host=2891635208))

    def test_incomplete(self):
        del self.packets["travelling-0"]
        self.reject("missing")

    def test_swapped_frames(self):
        for label, blob in list(self.packets.items()):
            other = "travelling-0" if label == "standing-2" else "standing-2"
            self.packets[other] = blob
            self.record["archives"][other] = sha(blob)
        self.reject("translation")

    def test_workflow_reuse(self):
        self.frame["workflow"] = self.record["frames"]["travelling-0"]["workflow"]
        self.reject("execution")

    def test_wrong_parent(self):
        self.frame["remote"]["parent"] = self.frame["native"]["checkpoint"]
        self.reject("identity")

    def test_false_match(self):
        for k, v in (("raw", "23"*32), ("bytes", 1)):
            with self.subTest(field=k):
                self.setUp()
                self.frame["remote"][k] = v
                self.reject("complete W2")

    def test_truncated_clock(self):
        self.frame["native"]["ticks"] -= 1
        self.reject("clock")

    def test_false_flags(self):
        for name in ("checkpoint_identical", "stream_identical"):
            with self.subTest(name=name):
                self.setUp()
                self.frame[name] = False
                self.reject("terminal image|complete W2")

    def test_resealed_wrong_window_or_time(self):
        for offset in (212, 244, 260, 380):
            with self.subTest(offset=offset):
                self.setUp()
                data = bytearray(gzip.decompress(self.packets["standing-2"]))
                size = len(data)//3
                data[offset] ^= 1
                data[size-32:size] = sha256(data[:size-32]).digest()
                blob = gzip.compress(bytes(data), mtime=0)
                self.packets["standing-2"] = blob
                self.record["archives"]["standing-2"] = sha(blob)
                self.reject("window metadata|physical clock")

    def test_changed_terminal_payload(self):
        data = bytearray(gzip.decompress(self.packets["standing-2"]))
        size = len(data)//3
        data[-100] ^= 1
        data[-32:] = sha256(data[-size:-32]).digest()
        blob = gzip.compress(bytes(data), mtime=0)
        self.packets["standing-2"] = blob
        self.record["archives"]["standing-2"] = sha(blob)
        self.frame["remote"]["checkpoint"] = sha(data[-size:])
        self.reject("terminal image")


if __name__ == "__main__":
    unittest.main()
