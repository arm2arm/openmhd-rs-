"""Independent controls for the Cartesian B01 opening analysis."""

import math
import struct
import unittest

from cartesian_opening import K, LIMIT, dot, predictions, review, symbol


def reference():
    table = predictions(8)
    rows = [b"cartesian-opening-v1 8 travelling 0"]
    for i in range(512):
        point = (i//64, (i//8) % 8, i % 8)
        a, t, b, d = table[(dot(K, point)+3) % 8]
        v = [x-k/math.sqrt(14) for x, k in zip(t, K)]
        pressure = (.66-(dot(v, v)+dot(b, b))/2)*2/3
        z = [x/512 for x in (1., *v, .66)] + [*a, *t, *b, 1., pressure, d, d, 0.]
        row = [f"{73:016x}{i:016x}".encode()] + [struct.pack(">d", x).hex().encode() for x in z]
        rows.append(b" ".join(row))
    return rows


class CartesianControls(unittest.TestCase):
    def test_constant_permutation_and_sign(self):
        for n in (8, 16, 32):
            self.assertEqual(symbol(n, (0, 0, 0)), (0., 0., 0.))
            a, b, c = symbol(n)
            self.assertLess(math.dist(symbol(n, (3, -1, 2)), (c, -a, b)), LIMIT)
            self.assertLess(math.dist(symbol(n, (n//2, 0, 0)), (0., 0., 0.)), LIMIT)

    def test_reader_rejects_offset_or_damaged_field(self):
        rows = reference()
        self.assertEqual(review(b"\n".join(rows), 8, "travelling", 0)[0]["cells"], 512)
        with self.assertRaisesRegex(ValueError, "ordered owner"):
            review(b"\n".join([rows[0], *reversed(rows[1:])]), 8, "travelling", 0)
        damaged = rows[-1].split()
        damaged[12] = b"0000000000000000"
        rows[-1] = b" ".join(damaged)
        with self.assertRaisesRegex(ValueError, "independent cell comparison"):
            review(b"\n".join(rows), 8, "travelling", 0)


if __name__ == "__main__":
    unittest.main()
