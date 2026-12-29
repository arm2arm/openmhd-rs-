"""Analytic control for the escape measurement. Run as a separate REANA job."""

import hashlib
import math
import struct
import tempfile
import unittest
from pathlib import Path

from measure import measure


def fixture(path, boost):
    raw = bytearray(42 * 8)
    raw[:8] = b"galaxy06"
    struct.pack_into("<d", raw, 8, 1.0)  # Unit gravitational constant.
    struct.pack_into("<Q", raw, 41 * 8, 3)
    # Three unit masses at 20 kpc. The second is above the escape speed
    # computed with interior matter alone, but is bound by the outer halo.
    # The third has enough energy but falls in. The first is moving out
    # with a transverse component large enough to make it unbound.
    for name, direction, u, v in [(1, 1, 3.0, 3.0), (2, -1, -3.5, 0), (3, 0, 0, -5.0)]:
        dx, dy = (20 * direction, 0) if direction else (0, 20)
        raw.extend(struct.pack("<Q12d", name, 250 + dx, 250 + dy, 250, 1,
                               100 + 0.5 * ((u + boost)**2 + v**2),
                               u + boost, v, 0, 0.01, 0, 0, 0))
    raw.extend(struct.pack("<Q", 3))
    for name, kind, mass, dx in [(4, 1, 50, -1), (5, 2, 50, 1), (6, 0, 200, 100)]:
        raw.extend(struct.pack("<QQ9d", name, kind, mass, 0, 0, 250 + dx, 250, 250, boost, 0, 0))
    path.write_bytes(raw + hashlib.sha256(raw).digest())


class Escape(unittest.TestCase):
    def test_outward_unbound_flux_and_crossing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "state.bin"
            for boost in (0, -100):
                fixture(path, boost)
                previous = {i: (19.9, 8e9, True) for i in (1, 2, 3)}
                row, current = measure(path, 0, False, previous)
                shell = row["shells"][20]
                self.assertEqual(shell["cells"], 3)
                self.assertEqual(shell["crossings"], 1)
                self.assertEqual(shell["crossed_mass"], 8e9)
                self.assertEqual(shell["unbound_outside"], 1e10)
                self.assertEqual(row["outward_unbound"], 1e10)
                self.assertEqual(row["shells"][200]["unbound_out"], 0)
                self.assertAlmostEqual(shell["max_speed_ratio"], math.sqrt(18 / 14.3))
                factor = 1e10 * 31557600 / 3.085677581491367e16 / 10
                self.assertAlmostEqual(shell["out"], 6.5 * factor)
                self.assertAlmostEqual(shell["inward"], 5 * factor)
                self.assertAlmostEqual(shell["unbound_out"], 3 * factor)
                repeated, _ = measure(path, 0, False, current)
                self.assertEqual(repeated["shells"][20]["crossings"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
