"""Independent controls for the native tick-bin replay."""
import io
import unittest
from fractions import Fraction as F

from compare_coupled_branches import ABSENT, Face
from review_native_tick_bins import MIN_SUBNORMAL, PhysicalRecords, check_bin, float_enclosure


def crossing():
    face = Face((F(1),) * 9, (F(-1),) * 8 + (F(3),), (F(2),) * 8)
    words = [F(0), F(0), F(2), F(0), *([F(0)] * 8), *([F(1, 2)] * 8),
             *([F(2)] * 8), *([F(0)] * 8)]
    return face, words


class NativeTickBinTests(unittest.TestCase):
    def test_signed_cancellation_has_positive_absolute_exposure_and_separate_gcl(self):
        face, words = crossing()
        peaks, positive = check_bin(face, (0, 4, 0, 4), F(1), F(1, 4), words)
        self.assertTrue(positive)
        self.assertEqual(peaks, dict(area=0, gcl=0, signed_flux=0, absolute_net_flux=0))
        for index, message in [(2, "rational area"), (4, "rational signed_flux"),
                               (12, "rational absolute_net_flux"), (20, "rational gcl")]:
            changed = words.copy()
            changed[index] += 1
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, message):
                check_bin(face, (0, 4, 0, 4), F(1), F(1, 4), changed)

    def test_duration_enclosure_and_clock_bound_are_checked_independently(self):
        face, words = crossing()
        tick = F(1, 4) - F(1, 1 << 60)
        residual = 1 - 4 * tick
        words[:2] = [residual, residual]
        words[3] = 3 * residual
        words[28:] = [residual] * 8
        self.assertTrue(check_bin(face, (0, 4, 0, 4), F(1), tick, words)[1])
        for index, message in [(0, "signed step-duration"), (3, "clock-weight"), (29, "clock-weight")]:
            changed = words.copy()
            changed[index] = 0
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, message):
                check_bin(face, (0, 4, 0, 4), F(1), tick, changed)
        inflated = words.copy()
        inflated[28] = 2 * residual
        with self.assertRaisesRegex(ValueError, "clock-weight"):
            check_bin(face, (0, 4, 0, 4), F(1), tick, inflated)
        self.assertEqual(float_enclosure(MIN_SUBNORMAL / 4), (0, MIN_SUBNORMAL))
        self.assertEqual(float_enclosure(-MIN_SUBNORMAL / 4), (-MIN_SUBNORMAL, 0))

    def test_absent_face_requires_zero_area_flux_correction_and_bounds(self):
        tags = (0, 7, 3, 7)
        words = [F(0)] * 36
        _, positive = check_bin(ABSENT, tags, F(7), F(1), words)
        self.assertFalse(positive)
        for k, message in [(2, "zero area"), (4, "zero signed_flux"), (12, "zero absolute_net_flux"),
                           (20, "zero gcl"), (28, "clock-weight")]:
            changed = words.copy()
            changed[k] = MIN_SUBNORMAL
            with self.subTest(k=k), self.assertRaisesRegex(ValueError, message):
                check_bin(ABSENT, tags, F(7), F(1), changed)

    def test_tick_bin_reader_requires_each_half_once_at_the_physical_step_end(self):
        def line(begin, end):
            return f"DE_BIN 0 5 {begin} {end} ".encode() + b" ".join([b"0000000000000000"] * 36) + b"\n"

        first, second = line(0, 2), line(2, 5)
        for rows, message in [(first + second, None), (first, "complete ordered"),
                              (second + first, "complete ordered"), (first + first, "complete ordered"),
                              (first + second + second, "placement or count"),
                              (first + b"FACE injected\n" + second, "finish an accepted step")]:
            data = b"FACE old\n" + rows + b"COVERAGE end\n"
            stream = PhysicalRecords(io.BytesIO(data))
            self.assertEqual(stream.readline(), b"FACE old\n")
            with self.subTest(message=message):
                if message:
                    with self.assertRaisesRegex(ValueError, message):
                        stream.readline()
                        stream.take(0, 5)
                else:
                    self.assertEqual(stream.readline(), b"COVERAGE end\n")
                    self.assertEqual(len(stream.take(0, 5)), 2)
                    self.assertEqual(stream.readline(), b"")
