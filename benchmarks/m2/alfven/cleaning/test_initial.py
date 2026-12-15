"""Negative controls for the original checkpoint-free start and strict W2–9 links."""
from io import BytesIO
import unittest

from early import STRICT
from initial import RECORDER, arguments, check_replay, links
from replay import BINARY, SOURCE, sha
from test_replay import envelope, seal


class StrictWaves(unittest.TestCase):
    def test_registered_mode(self):
        for n in range(1, 10):
            case = dict(window=n, parent=None if n == 1 else "a"*64)
            args = arguments(case, "travelling-2")
            self.assertEqual(args[0].split("-")[-1], "checkpoint" if n == 1 else "resume")
            self.assertEqual("parent.bin" in args, n != 1)
            self.assertEqual(args[-1], "checkpoint.bin")
        for n, parent in ((0, None), (1, "b"*64), (2, None), (10, "a"*64), (True, None)):
            with self.assertRaises(ValueError):
                arguments(dict(window=n, parent=parent), "standing-0")

    def test_only_the_terminal_link_changes_at_startup(self):
        def raw(digest, parent="-"):
            return f"EVENT_WINDOW_BEGIN 1 {parent}\nCELL 1\nEVENT_CHECKPOINT 1 82500 {digest}\n".encode()

        old, new = "a"*64, "b"*64
        case = dict(window=1, parent=None, checkpoint=old)
        self.assertEqual(links(BytesIO(raw(new)), case, None, new), (sha(raw(new)), sha(raw(old))))
        for data in (raw(old), raw(new, "0"*64), raw(new)+raw(new), raw(new).split(b"\n", 1)[1]):
            with self.assertRaises(ValueError):
                links(BytesIO(data), case, None, new)
        with self.assertRaises(ValueError):
            links(BytesIO(raw(new)), case, "0"*64, new)

    def test_incoming_strict_link(self):
        begin, end, parent, target = (c*64 for c in "abcd")
        case = dict(window=9, parent=begin, checkpoint=end)
        data = f"EVENT_WINDOW_BEGIN 9 {parent}\nEVENT_CHECKPOINT 9 82500 {target}\n".encode()
        expected = f"EVENT_WINDOW_BEGIN 9 {begin}\nEVENT_CHECKPOINT 9 82500 {end}\n".encode()
        self.assertEqual(links(BytesIO(data), case, parent, target), (sha(data), sha(expected)))
        for candidate in (begin, None):
            with self.assertRaises(ValueError):
                links(BytesIO(data), case, candidate, target)

    def test_resealed_payload_and_wrong_build(self):
        old = envelope(*map(bytes.fromhex, STRICT))
        recorded = envelope(*map(bytes.fromhex, RECORDER))
        rounded = envelope(*map(bytes.fromhex, (SOURCE, BINARY)))
        self.assertEqual(check_replay(old, sha(old), recorded), sha(recorded))
        for index in (32, 55, 136, 310, 82001, 82467):
            changed = bytearray(recorded[:-32])
            changed[index] ^= 1
            with self.assertRaises(ValueError):
                check_replay(old, sha(old), seal(bytes(changed)))
        for a, b in ((old, rounded), (rounded, recorded), (recorded, old)):
            with self.assertRaises(ValueError):
                check_replay(a, sha(a), b)


if __name__ == "__main__":
    unittest.main()
