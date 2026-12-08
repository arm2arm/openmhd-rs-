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

    def test_primary_rounding_replays_recorded_negative_seam_and_requires_its_winding(self):
        owner = "0" * 31 + "1"
        anchor = struct.unpack(">d", bytes.fromhex("3f7587da9b7d1764"))[0]
        drift = struct.unpack(">d", bytes.fromhex("bfa7a6bca5c20a9f"))[0]
        elapsed = struct.unpack(">d", bytes.fromhex("3f5c5466abe73be6"))[0]
        wrapped = struct.unpack(">d", bytes.fromhex("3fefffe999000934"))[0]
        origin = {owner: (Fraction(anchor), Fraction(1, 4), Fraction(3, 4))}
        velocity = {owner: (Fraction(drift) - 3, Fraction(0), Fraction(0))}

        def capture(winding):
            point = [wrapped, 0.25, 0.75]
            row = [b"CELL", owner.encode(), str(winding).encode(), b"0", b"0"]
            row.extend(struct.pack(">d", value).hex().encode() for value in point + [0.] * 32)
            return RawLines(io.BytesIO(b" ".join(row) + b"\nEND_SNAPSHOT 1\n"))

        points, winding, _ = positions(
            capture(-1), origin, velocity, 1, Fraction(elapsed), once_rounded=True, round_primary=True,
        )
        self.assertEqual(points[owner][0], Fraction(wrapped))
        self.assertEqual(winding[owner], (-1, 0, 0))
        with self.assertRaisesRegex(ValueError, "different rounded split translation"):
            positions(capture(-1), origin, velocity, 1, Fraction(elapsed), once_rounded=True)
        with self.assertRaisesRegex(ValueError, "different rounded split translation"):
            positions(capture(0), origin, velocity, 1, Fraction(elapsed), once_rounded=True, round_primary=True)

    def test_primary_that_rounds_to_upper_seam_replays_lower_seam(self):
        owner = "0" * 31 + "1"
        origin = {owner: (Fraction(1, 2), Fraction(1, 4), Fraction(3, 4))}
        velocity = {owner: (-Fraction(1, 2) - Fraction(1, 1 << 55), Fraction(0), Fraction(0))}
        row = [b"CELL", owner.encode(), b"0", b"0", b"0"]
        row.extend(struct.pack(">d", value).hex().encode() for value in [0., .25, .75] + [0.] * 32)
        stream = RawLines(io.BytesIO(b" ".join(row) + b"\nEND_SNAPSHOT 1\n"))
        points, winding, _ = positions(
            stream, origin, velocity, 1, Fraction(1), once_rounded=True, round_primary=True,
        )
        self.assertEqual(points[owner][0], Fraction(0))
        self.assertEqual(winding[owner], (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
