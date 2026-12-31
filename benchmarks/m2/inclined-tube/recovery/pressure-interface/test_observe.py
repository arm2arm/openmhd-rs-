"""Independent checks for the archived field reader and the stencil."""
import struct
import unittest

from observe import clocks, interface, sphere, unpack


class Check(unittest.TestCase):
    def test_graph(self):
        n = 8
        self.assertEqual(len(set(sphere(n, 0))), 25)
        self.assertIn(6, set(sphere(n, 0)))
        self.assertNotIn(5, set(sphere(n, 0)))
        b = [(0., 0., 0.)]*(2*n**3)
        self.assertFalse(any(interface(n, b)))
        b[0] = (2., 0., 0.)
        b[2] = (1., 0., 0.)
        expected = {0, 1, n-1, n, n*n-n, n*n, len(b)-n*n}
        self.assertEqual({i for i, v in enumerate(interface(n, b)) if v}, expected)
        b[0] = (1., 1., 0.)
        self.assertTrue(interface(n, b)[2])
        with self.assertRaises(ValueError):
            interface(n, b[:-1])

    def test_clock(self):
        self.assertEqual(clocks(32, "track"), [0, 22, 24, 26, 64, 96, 128])
        self.assertEqual(clocks(32, "short"), [0, 22, 23, 24, 25, 26])
        data = b"PAIRED_TUBE_1 16\n"+b"".join(struct.pack("<Q", i)+bytes(208*2*16**3)
                                                  for i in (0, 11, 12, 13))
        self.assertEqual([i for i, _ in unpack(data, 16, "short")], [0, 11, 12, 13])
        for damaged in (data[:-1], data+b"x", data.replace(b"\x0b", b"\x0c", 1)):
            with self.assertRaises(ValueError):
                list(unpack(damaged, 16, "short"))
