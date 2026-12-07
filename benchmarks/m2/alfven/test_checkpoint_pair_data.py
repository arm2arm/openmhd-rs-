from fractions import Fraction
import gzip
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

from checkpoint_pair_data import PairWriter, endpoint_cells, exchange_terms, records
from compare_coupled_branches import Step
from compare_metric_event_windows import compare
from review_evolution import RawLines
from review_initial import number
from review_metric_event_window import face_key
from test_metric_window_pair import word


OWNER = b"00000000000000010000000000000000"
PEER = b"00000000000000010000000000000001"
SNAPSHOT = b" ".join([b"CELL", OWNER, b"0", b"0", b"0", *map(word, range(1, 36))]) + b"\n"
ROW = (b"EVENT_EXCHANGE", OWNER, PEER, b"0", b"-1", b"0", *map(word, [1.] * 22 + [0.] * 32))
SCHEMA = "m2c-oblique-metric-checkpoint-review-v1"


def write_control(directory, level, *, missing=False):
    target = directory / f"{level}.gz"
    ledgers = []
    width = 2 >> level
    with gzip.open(target, "xb") as stream:
        writer = PairWriter(stream)
        writer.start(SNAPSHOT)
        for t in range(0, 2, width):
            row = ROW if not missing or t == 0 else (*ROW[:2], OWNER, *ROW[3:])
            writer.interval(t, t + width, width, [row])
            ledgers.append(dict(first=t, last=t + width, stages={"corrector": {"faces": 1}}))
        writer.finish(SNAPSHOT)
    native = dict(case=dict(event_level=level, n=1), stdout_sha256="b" * 64, returncode=0, timed_out=False)
    descriptor = writer.identity(target, native)
    review = dict(schema=SCHEMA, passed=True, case=native["case"], raw_sha256=native["stdout_sha256"],
                  pair_records=descriptor, initial_gas=[1., 0., 0., 0., 1.], intervals=len(ledgers),
                  clock=dict(ticks=2, duration=2., plan_sha256="standalone-control",
                             counts={str(level): len(ledgers)}), ledgers=ledgers)
    return target, native, review


def raw_branch(args, *, missing=False):
    _, native, review = args
    field = Fraction(math.hypot(1., 0.1))
    momentum = Fraction(math.sqrt(2.))
    yield dict(level=native["case"]["event_level"], initial=hashlib.sha256(SNAPSHOT).hexdigest(),
               ticks=2, duration=Fraction(2), intervals=len(review["ledgers"]), plan_sha256="standalone-control",
               scales=(Fraction(1), momentum, momentum, momentum, Fraction(1), field, field, field, Fraction(2)))
    for ledger in review["ledgers"]:
        first, last = ledger["first"], ledger["last"]
        row = ROW if not missing or first == 0 else (*ROW[:2], OWNER, *ROW[3:])
        yield Step(first, last, Fraction(last - first), {face_key(row): exchange_terms(row)},
                   endpoint_cells(SNAPSHOT) if last == 2 else {})


class CheckpointPairDataTests(unittest.TestCase):
    def test_lossless_pair_preserves_complete_report_and_face_sensitivity(self):
        for changed in (False, True):
            with self.subTest(changed=changed), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                c = write_control(root, 0)
                f = write_control(root, 1, missing=changed)
                expected = compare(raw_branch(c), raw_branch(f, missing=changed))
                measured = compare(records(*c), records(*f))
                self.assertEqual(measured, expected)
                self.assertEqual(measured["passed"], not changed)
                self.assertEqual(measured["exchanges"]["counts"]["coarse_only"], int(changed))
                self.assertEqual(compare(raw_branch(c), records(*f)), expected)

    def test_changed_artifact_or_reviewed_stage_inventory_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path, native, review = write_control(Path(temp), 0)
            review["ledgers"][0]["stages"]["corrector"]["faces"] = 2
            with self.assertRaisesRegex(ValueError, "original C02 interval and faces"):
                list(records(path, native, review))
            review["ledgers"][0]["stages"]["corrector"]["faces"] = 1
            with path.open("ab") as stream:
                stream.write(b"changed")
            with self.assertRaisesRegex(ValueError, "original C02 pair-record bytes"):
                list(records(path, native, review))

    def test_original_reviewed_wave_step_round_trips_every_face(self):
        # The launcher stages a measured 8-cubed first interval and its
        # exact captured receipt. This control measures the data format.
        native = json.loads(Path("sample-native.json").read_bytes())
        supplied = json.loads(Path("sample-origin.json").read_bytes())
        self.assertEqual(native["stdout_sha256"], supplied["native_stdout_sha256"])
        self.assertEqual(native["returncode"], 0)
        self.assertFalse(native["timed_out"])
        exchange_rows, final_cells, snapshots = [], [], []
        with gzip.open("sample-native.gz", "rb") as source:
            stream = RawLines(source)
            dt = None
            while line := stream.line():
                kind = line.partition(b" ")[0]
                if kind == b"EVENT_STEP":
                    dt = number(line.split()[-2])
                elif kind == b"EVENT_EXCHANGE":
                    exchange_rows.append(line.split())
                elif kind == b"SNAPSHOT":
                    snapshots.append(line)
                    final_cells = []
                elif kind == b"CELL":
                    final_cells.append(line)
            stream.finish(native)
        self.assertEqual(len(exchange_rows), native["counts"]["EVENT_EXCHANGE"])
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(len(final_cells), native["case"]["n"]**3)
        self.assertGreater(dt, 0)
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "pair.gz"
            with gzip.open(target, "xb") as stream:
                writer = PairWriter(stream)
                writer.start(snapshots[0])
                writer.interval(0, 1, dt, exchange_rows)
                writer.finish(b"".join(final_cells))
            # The one-interval codec control uses the recorded Heun width
            # as its whole clock. It does not publish an evolution verdict.
            selected = dict(native, case=dict(native["case"], event_level=0))
            review = dict(schema=SCHEMA, passed=True, case=selected["case"], raw_sha256=selected["stdout_sha256"],
                          pair_records=writer.identity(target, selected),
                          initial_gas=[1., 0., 0., 0., 1.], intervals=1,
                          clock=dict(ticks=1, duration=dt, counts={"0": 1}, plan_sha256="one-interval-control"),
                          ledgers=[dict(first=0, last=1, stages={"corrector": {"faces": len(exchange_rows)}})])
            _, step = list(records(target, selected, review))
            self.assertEqual(step.faces, {face_key(row): exchange_terms(row) for row in exchange_rows})
            self.assertEqual(step.cells, endpoint_cells(b"".join(final_cells)))
            size = target.stat().st_size
            original_size = Path("sample-native.gz").stat().st_size
            self.assertLess(size, original_size)
            Path("size.json").write_text(json.dumps(dict(
                case="one reviewed native step", original_bytes=original_size, pair_record_bytes=size,
                faces=len(step.faces), endpoint_cells=len(step.cells), origin=supplied), sort_keys=True))
