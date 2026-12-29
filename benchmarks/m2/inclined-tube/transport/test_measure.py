"""Independent reader controls to run on REANA."""
import array
import io
import math
import struct
import unittest

import measure as m


class Reader(unittest.TestCase):
    def test_translation(self):
        n = 16
        count = 2*n**3
        self.assertEqual(m.previous(0, n, 1), 15 + n*15 + n*n*30)
        self.assertEqual(m.previous(1+n+2*n*n, n, 1), 0)
        self.assertEqual(m.previous(153, n, n), 153)
        # Shift a manufactured pair of opposite fields forward without using previous().
        def pair(delta):
            state = array.array("d", [0.]) * (9*count)
            for x, sign in ((0, 1.), (1, -1.)):
                i = 9*(x+delta+n*delta+n*n*2*delta)
                state[i], state[i+4] = sign, sign
            return state
        old, new = pair(0), pair(1)
        good = m.measures(new, old, n, 1, 2., 2.)
        self.assertEqual(good["relative_rms_b"], 0.)
        self.assertEqual(good["relative_rms_a"], 0.)
        self.assertEqual(good["energy_over_initial"], 1.)
        self.assertEqual(good["mean_abs_axial_over_initial_rms"], 0.)
        self.assertGreater(m.measures(new, old, n, -1, 2., 2.)["relative_rms_b"], 1.)

    def test_damage(self):
        packet = struct.pack("<Q9d", 3, *range(9))
        row, digest = m.frame(io.BytesIO(packet), 3, 1)
        self.assertEqual(list(row), list(range(9)))
        self.assertEqual(digest, m.sha(packet[8:]))
        for data in (b"", packet[:-1], packet[1:], packet[:-8]+struct.pack("<d", math.nan),
                     packet[:-8]+struct.pack("<d", math.inf)):
            with self.assertRaises(ValueError):
                m.frame(io.BytesIO(data), 3, 1)
        with self.assertRaises(ValueError):
            m.frame(io.BytesIO(packet), 4, 1)
        with self.assertRaisesRegex(ValueError, "header"):
            m.read(io.BytesIO(b"TUBE_A1 32 fixed 1 seed\n"), 16, "fixed", 1, "seed", b"")

    def test_schedule(self):
        self.assertEqual(m.checkpoints(16, "fixed", 1, "full"), [0, 64, 1024])
        self.assertEqual(m.checkpoints(64, "fixed", 2, "short"), [0, 512])
        for case in [(64, "fixed", 1, "full"), (16, "boost", 2, "short"),
                     (32, "fixed", 0, "seed"), (8, "fixed", 1, "seed")]:
            with self.assertRaises(ValueError):
                m.checkpoints(*case)


if __name__ == "__main__":
    unittest.main()
