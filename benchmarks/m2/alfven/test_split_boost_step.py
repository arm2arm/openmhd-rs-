"""Control the independent split-lift reader on an exact lost-low-part case."""

from fractions import Fraction
import io
import struct
import unittest

from review_evolution import RawLines, positions


class SplitBoostStepTests(unittest.TestCase):
    def test_once_rounded_positions_keep_the_velocity_low_part(self):
        owner = "0" * 31 + "1"
        origin = {owner: (Fraction(1, 2), Fraction(1, 4), Fraction(3, 4))}
        low = Fraction(1, 1 << 55)
        velocity = {owner: (-Fraction(1, 2) + low, Fraction(0), Fraction(0))}

        def capture(x):
            point = [x, 0.25, 0.75]
            row = [b"CELL", owner.encode(), b"0", b"0", b"0"]
            row.extend(struct.pack(">d", value).hex().encode() for value in point + [0.] * 32)
            return RawLines(io.BytesIO(b" ".join(row) + b"\nEND_SNAPSHOT 1\n"))

        points, winding, _ = positions(
            capture(float(low)), origin, velocity, 1, Fraction(1), once_rounded=True,
        )
        self.assertEqual(points[owner], (low, Fraction(1, 4), Fraction(3, 4)))
        self.assertEqual(winding[owner], (0, 0, 0))
        with self.assertRaisesRegex(ValueError, "different rounded split translation"):
            positions(capture(0.), origin, velocity, 1, Fraction(1), once_rounded=True)


if __name__ == "__main__":
    unittest.main()
