from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from compare_coupled_branches import Face, Step
from compare_metric_event_windows import compare
from oblique_wave import END
from review_checkpoint_window import checkpoint_snapshot, measure_checkpoint_group, read_checkpoint, read_interval, read_schedule
from review_evolution import RawLines, positions
from reuse_first_window_review import OriginalTrace


def word(value):
    return struct.pack(">d", value).hex()


def schedule_bytes(start, duration, cap, window=2):
    ticks = 1 << 20
    bracket = 1 << 58
    absolute = float(Fraction(start) + Fraction(duration) / 2)
    return (
        f"EVENT_WINDOW_BEGIN {window} {'f' * 64}\n"
        f"CLOCK 20 {ticks} {' '.join(map(word, (start, cap, cap, duration)))}\n"
        "EVENT_PLAN 1 1\n"
        f"EVENT_FACE a b 0 0 0 0 60 {bracket} {bracket} {3 * bracket} {3 * bracket} {ticks // 2} 0 "
        f"{word(duration / 2)} {word(absolute)}\n"
        "EVENT_LEVEL 8 256\nEVENT_LEVEL 9 512\nEVENT_LEVEL 10 1024\n"
    ).encode()


class WindowReviewTests(unittest.TestCase):
    def test_grouped_checkpoint_streams_advance_in_physical_time_and_close_separately(self):
        batches = []

        def replay(name, times):
            accepted = []
            for time in times:
                report = yield SimpleNamespace(time=time, name=name)
                accepted.append(report)
            return accepted

        def review(requests, workers):
            self.assertEqual(workers, 4)
            rows = [(req.name, req.time) for req in requests]
            batches.append(rows)
            return rows

        with patch("review_checkpoint_window.measure_snapshot_group", side_effect=review):
            reports = measure_checkpoint_group(
                [replay("coarse", (0., .5, 1.)), replay("fine", (0., .25, .5, .75, 1.))], 4)
        self.assertEqual(batches, [[("coarse", 0.), ("fine", 0.)], [("fine", .25)],
                                   [("coarse", .5), ("fine", .5)], [("fine", .75)],
                                   [("coarse", 1.), ("fine", 1.)]])
        self.assertEqual(reports, [[("coarse", 0.), ("coarse", .5), ("coarse", 1.)],
                                   [("fine", 0.), ("fine", .25), ("fine", .5), ("fine", .75), ("fine", 1.)]])

    def test_actual_checkpoint_words_and_same_native_handoff(self):
        facts = json.loads(Path("restart.json").read_bytes())
        case = dict(wave="travelling", n=3, cap_count=128,
                    binary=facts["case"]["binary"], catalog_sha256=facts["catalog"])
        first, second = [read_checkpoint(Path(name).read_bytes(), case) for name in ("first.bin", "second.bin")]
        self.assertEqual((first["window"], first["level"]), (1, 10))
        self.assertEqual((second["window"], second["level"]), (2, 8))
        previous, resumed = (Path(name).read_bytes() for name in ("first-end.txt", "second-start.txt"))
        self.assertEqual(previous, resumed)
        self.assertEqual(first["time"], facts["windows"][0]["end"])
        self.assertEqual(first["time"], facts["windows"][1]["start"])
        self.assertEqual(second["time"], facts["windows"][1]["end"])
        self.assertEqual(first["initial_gas"], second["initial_gas"])
        faces = previous.count(b"POLYGON ") // 2
        header = f"SNAPSHOT 0 27 {faces} {word(first['time'])}\n".encode()
        snapshot = header + resumed + b"END_SNAPSHOT 0\n"
        self.assertEqual(checkpoint_snapshot(snapshot, first), facts["windows"][0]["last"])
        with self.assertRaisesRegex(ValueError, "checkpoint and native snapshot disagree"):
            checkpoint_snapshot(snapshot, second)
        checkpoint = bytearray(Path("first.bin").read_bytes())
        checkpoint[100] ^= 1
        with self.assertRaisesRegex(ValueError, "sealed metric checkpoint"):
            read_checkpoint(checkpoint, case)

    def test_midperiod_clock_checks_absolute_time_and_compulsory_face(self):
        start, cap = .125, END / 128
        case = dict(window=2, cap_count=128)
        body = schedule_bytes(start, cap, cap)
        schedule = read_schedule(RawLines(io.BytesIO(body)), case, {"a", "b"}, start, "f" * 64)
        self.assertEqual(schedule["required"], {524288: {("a", "b", (0, 0, 0))}})
        prefix = b"CLOCK "
        self.assertEqual(schedule["plan_sha256"], hashlib.sha256(body[body.index(prefix):]).hexdigest())
        ticks = schedule["ticks"]
        first, last = ticks // 2, ticks // 2 + ticks // 256
        dt = Fraction(cap) * Fraction(last - first, ticks)
        now = [cap, cap, float(Fraction(start) + Fraction(cap) / 2),
               float(Fraction(start) + Fraction(cap) * Fraction(last, ticks)), float(dt), float(dt / 2)]
        row = f"EVENT_STEP 1 1 256 20 {ticks} {first} {last} smooth smooth {' '.join(map(word, now))}".encode()
        self.assertEqual(read_interval(row.split(), schedule, 8, first)[:3], (last, now[3], float(dt)))
        now[3] -= start
        wrong = f"EVENT_STEP 1 1 256 20 {ticks} {first} {last} smooth smooth {' '.join(map(word, now))}".encode()
        with self.assertRaisesRegex(ValueError, "positive, contiguous Heun time"):
            read_interval(wrong.split(), schedule, 8, first)
        other = body.replace(word(float(Fraction(start) + Fraction(cap) / 2)).encode(), word(cap / 2).encode(), 1)
        with self.assertRaisesRegex(ValueError, "unique represented time"):
            read_schedule(RawLines(io.BytesIO(other)), case, {"a", "b"}, start, "f" * 64)

    def test_terminal_clock_stays_on_the_exact_period(self):
        cap = END / 128
        start = END - cap - 2. ** -42
        half = .5 * (END - start)
        case = dict(window=2, cap_count=128)
        read = lambda body: read_schedule(RawLines(io.BytesIO(body)), case, {"a", "b"}, start, "f" * 64)
        schedule = read(schedule_bytes(start, half, cap))
        self.assertEqual(schedule["duration"], half)
        next_window = dict(case, window=3)
        last_start = schedule["end"]
        last_body = schedule_bytes(last_start, END - last_start, cap, window=3)
        terminal = read_schedule(RawLines(io.BytesIO(last_body)), next_window, {"a", "b"}, last_start, "f" * 64)
        self.assertEqual(terminal["end"], END)
        with self.assertRaisesRegex(ValueError, "representable capped clock"):
            read(schedule_bytes(start, cap, cap))

    def test_periodic_winding_is_measured_relative_to_the_checkpoint(self):
        words = [b"CELL", b"owner", b"3", b"-3", b"4"] + [word(v).encode() for v in (1/16, 0., 0.)]
        payload = b" ".join(words + [word(1.).encode()] * (40 - len(words))) + b"\nEND_SNAPSHOT 1\n"
        anchor = {"owner": (Fraction(15, 16), Fraction(0), Fraction(0))}
        velocity = {"owner": (Fraction(1, 8), Fraction(0), Fraction(0))}
        winding = {"owner": (2, -3, 4)}
        result = positions(RawLines(io.BytesIO(payload)), anchor, velocity, 1, Fraction(1), starting_winding=winding)
        self.assertEqual(result[1], {"owner": (3, -3, 4)})
        with self.assertRaisesRegex(ValueError, "lifted endpoint"):
            positions(RawLines(io.BytesIO(payload.replace(b" 3 ", b" 2 ", 1))), anchor, velocity, 1,
                      Fraction(1), starting_winding=winding)

    def test_pair_counts_nonuniform_bins_and_rejects_a_different_plan(self):
        def branch(level, cuts, plan):
            yield dict(level=level, initial="same", ticks=4, duration=Fraction(4),
                       scales=(Fraction(1),) * 9, intervals=len(cuts) - 1, plan_sha256=plan)
            values = [word(1.).encode()] * 5
            field = [word(1.).encode()] * 3
            cells = {b"owner": ((word(1.).encode(),), values, field)}
            rate = Face((Fraction(1),) * 9, (Fraction(1),) * 9, (Fraction(0),) * 8)
            for a, b in zip(cuts, cuts[1:]):
                yield Step(a, b, Fraction(b - a), {("owner", "peer", (0, 0, 0)): rate}, cells)

        a, b = [0, 3, 4], [0, 1, 3, 4]
        result = compare(branch(0, a, "same"), branch(1, b, "same"))
        self.assertTrue(result["passed"])
        self.assertEqual(result["intervals"], [2, 3])
        with self.assertRaisesRegex(ValueError, "adjacent levels of one immutable physical path"):
            compare(branch(0, a, "same"), branch(1, b, "different"))

    def test_exact_native_digest_rejects_changed_physical_word_in_projected_trace(self):
        older_header = b"old-profile travelling 512 4 128 8\n"
        cell = b"CELL 0123 0000000000000000\n"
        original = older_header + cell
        receipt = dict(native_stdout_bytes=len(original),
                       stdout_sha256=hashlib.sha256(original).hexdigest(),
                       counts={"old-profile": 1, "CELL": 1})

        def compare_cell(body):
            raw = RawLines(io.BytesIO(b"new-profile\nEVENT_WINDOW_BEGIN 1 -\n" + body + b"EVENT_CHECKPOINT 1 32 x\n"))
            self.assertEqual(raw.line(), b"new-profile\n")
            projected = RawLines(OriginalTrace(raw, older_header))
            self.assertEqual(projected.line(), older_header)
            self.assertEqual(raw.line(), b"EVENT_WINDOW_BEGIN 1 -\n")
            projected.line()
            self.assertEqual(raw.line(), b"EVENT_CHECKPOINT 1 32 x\n")
            projected.finish(receipt)

        compare_cell(cell)
        with self.assertRaisesRegex(ValueError, "native stdout hash"):
            compare_cell(cell.replace(b"0000000000000000", b"0000000000000001"))
