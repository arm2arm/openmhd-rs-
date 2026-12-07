"""Analytic controls for the independent three-level event replay."""
import struct
import unittest
from fractions import Fraction as F
from io import BytesIO

from compare_coupled_branches import Face, Step
from review_certified_refinements import (
    check_witnesses, compare_three, interval_header, read_clock, read_schedules, read_windows,
    refinement_knots, write_intervals,
)

DIRECT = (b"A", b"B", (0, 0, 0))
IMAGE = (b"A", b"B", (1, 0, 0))
SCALES = (F(1),) * 9
ZERO_RATES = (F(0),) * 8


def word(value):
    return struct.pack(">d", value).hex().encode()


def witness(component, tick, elapsed):
    return (f"CLOCK_WITNESS A B 0 0 0 {component} {tick} 0 ".encode()
            + b" ".join((word(elapsed), word(elapsed))) + b"\n")


def face(mass=F(0), area=F(1)):
    rates = (mass, *ZERO_RATES[1:], area)
    return Face(rates, rates, ZERO_RATES)


def pieces(knots, mass):
    cells = {key: ((word(1),), (word(0),) * 5, (word(0),) * 3) for key in (b"A", b"B")}
    for left, right in zip(knots, knots[1:]):
        yield Step(left, right, F(right - left, 16), {DIRECT: face(mass), IMAGE: face(-mass)}, cells)


class CertifiedRefinementReplayTests(unittest.TestCase):
    def test_clock_binds_sequential_components_and_rounded_times(self):
        raw = b"CERTIFIED_CLOCK 10 1024 2\n" + witness(0, 5, F(5, 2048)) + witness(1, 11, F(11, 2048))
        ticks, required, components = read_clock(BytesIO(raw).readline, F(1, 2), {b"A", b"B"})
        self.assertEqual((ticks, required, components), (1024, {5: {DIRECT}, 11: {DIRECT}}, {DIRECT: [5, 11]}))
        for bad in (witness(0, 11, F(11, 2048)), witness(1, 11, F(5, 2048))):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "component and rounded"):
                prefix = b"CERTIFIED_CLOCK 10 1024 2\n" + witness(0, 5, F(5, 2048))
                read_clock(BytesIO(prefix + bad).readline, F(1, 2), {b"A", b"B"})

    def test_heun_weights_belong_to_the_connected_exact_interval(self):
        stamp = [F(3, 1024), F(6, 1024)] * 2 + [F(3, 1024), F(3, 2048)]
        row = b"INTERVAL 3 6 19 20 " + b" ".join(map(word, stamp))
        self.assertEqual(interval_header(row, 3, 6, F(1, 1024), 19), (20, F(3, 1024)))
        with self.assertRaisesRegex(ValueError, "connected geometry epochs"):
            interval_header(row, 3, 6, F(1, 1024), 18)
        with self.assertRaisesRegex(ValueError, "actual Heun stamps"):
            interval_header(row.rsplit(b" ", 1)[0] + b" " + word(F(3, 1024)), 3, 6, F(1, 1024), 19)

    def test_witness_requires_the_original_face_at_each_incidence(self):
        required = {4: {DIRECT}}
        positive, absent = face().old, face(area=F(0)).old
        entry = Face(absent, positive, ZERO_RATES)
        exit = Face(positive, absent, ZERO_RATES)
        check_witnesses({DIRECT: entry}, required, 0, 4)
        check_witnesses({DIRECT: exit}, required, 4, 8)
        for faces, interval in (({DIRECT: entry}, (4, 8)), ({IMAGE: exit}, (4, 8))):
            with self.subTest(faces=faces, interval=interval), self.assertRaisesRegex(
                ValueError, "compulsory actual positive Heun face"
            ):
                check_witnesses(faces, required, *interval)

    def test_adjacent_comparisons_replay_distinct_faces_without_cancellation(self):
        levels = [
            pieces([0, 4], F(0)),
            pieces([0, 2, 4], F(1, 2)),
            pieces([0, 1, 2, 3, 4], F(1, 2)),
        ]
        coarse, fine = compare_three(levels, SCALES, F(1, 16))
        self.assertEqual(coarse["exchanges"]["scaled"]["signed"][0], (F(1, 4), F(1, 4)))
        self.assertEqual(coarse["exchanges"]["scaled"]["absolute_net"][0], (F(1, 4), F(1, 4)))
        self.assertFalse(coarse["exchanges"]["within_pair_tolerance"])
        self.assertTrue(fine["exchanges"]["within_pair_tolerance"])
        self.assertEqual(fine["exchanges"]["counts"]["face_bins"], 8)
        self.assertTrue(fine["state"]["within_pair_tolerance"])

    def test_guarded_contact_replays_nested_physical_knots(self):
        ticks = 1 << 20
        left, right, witness = 100_001, 101_301, 100_653
        scale = 1 << 28
        a, b = left * scale + 2, left * scale + 3
        c, d = right * scale - 7, right * scale - 6
        row = f"REFINEMENT_WINDOW A B 0 0 0 0 48 {a} {b} {c} {d}\n".encode()
        windows = read_windows(BytesIO(row).readline, {DIRECT: [witness]}, ticks, F(1))
        self.assertEqual(windows, [(left, right)])
        previous = set()
        for level, stride in ((8, 32), (9, 16), (10, 8)):
            candidate = set(refinement_knots(ticks, level, {witness: {DIRECT}}, windows))
            reference = set(range(0, ticks + 1, ticks >> level)) | {left, right, witness}
            reference.update(k for k in range(left, right) if k % stride == 0)
            self.assertEqual(candidate, reference)
            self.assertTrue(previous < candidate)
            previous = candidate
        with self.assertRaisesRegex(ValueError, "same face and component"):
            read_windows(BytesIO(row).readline, {IMAGE: [witness]}, ticks, F(1))

    def test_clock_summary_rejects_an_omitted_guard_interval(self):
        ticks = 1 << 10
        expected = b"REFINEMENT_SCHEDULE 8 256 1024\nREFINEMENT_SCHEDULE 9 512 1024\nREFINEMENT_SCHEDULE 10 1024 1024\n"
        rows = read_schedules(BytesIO(expected).readline, ticks, {512: {DIRECT}}, [(0, ticks)])
        self.assertEqual(rows[8], dict(intervals=256, smallest_gap=4, largest_gap=4))
        self.assertEqual(rows[10], dict(intervals=1024, smallest_gap=1, largest_gap=1))
        with self.assertRaisesRegex(ValueError, "independently reconstructed clock"):
            read_schedules(BytesIO(expected.replace(b" 512 1024", b" 511 1024")).readline,
                           ticks, {512: {DIRECT}}, [(0, ticks)])

    def test_finest_interval_cannot_straddle_a_middle_clock_knot(self):
        levels = [pieces(knots, F(0)) for knots in ([0, 4], [0, 2, 4], [0, 3, 4])]
        with self.assertRaisesRegex(ValueError, "nested fine time bin"):
            compare_three(levels, SCALES, F(1, 16))

    def test_interleaved_intervals_are_dispatched_in_each_levels_chronological_order(self):
        blocks = [
            b"INTERVAL 0 4\nSTAGE P\nCELL 4\nFACE 0 4\n",
            b"INTERVAL 0 2\nSTAGE P\nCELL 2\nFACE 0 2\n",
            b"INTERVAL 0 1\nSTAGE P\nCELL 1\nFACE 0 1\n",
            b"INTERVAL 1 2\nSTAGE P\nCELL 2\nFACE 1 2\n",
            b"INTERVAL 2 4\nSTAGE P\nCELL 4\nFACE 2 4\n",
        ]
        levels = (8, 9, 10, 10, 9)
        footer = b"REFINEMENT_LEVEL 8 1 4\n"
        trace = b"".join(f"REFINEMENT_STEP {level}\n".encode() + body
                         for level, body in zip(levels, blocks)) + footer
        outputs = {level: BytesIO() for level in {8, 9, 10}}
        self.assertEqual(write_intervals(BytesIO(trace).readline, outputs), footer)
        for level, output in outputs.items():
            self.assertEqual(output.getvalue(), b"".join(body for owner, body in zip(levels, blocks)
                                                         if owner == level))
        with self.assertRaisesRegex(ValueError, "unselected refinement level"):
            write_intervals(BytesIO(trace).readline, {8: BytesIO()})


if __name__ == "__main__":
    unittest.main()
