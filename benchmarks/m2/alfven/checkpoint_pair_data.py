"""Lossless inputs for the physical comparison of reviewed C02 checkpoints."""

from fractions import Fraction
import gzip
import hashlib
import math
import struct

from compare_coupled_branches import Face, Step, exact
from evolution_inputs import sha
from oblique_wave import AMPLITUDE
from review_evolution import initial_scales
from review_initial import require


SCHEMA = "m2c-checkpoint-pair-records-v1"
MAGIC = b"C02PAIR1"
INTERVAL = struct.Struct(">IIdI")
FACE_KEY = struct.Struct(">16s16siii")
FACE = struct.Struct(">16s16siii26d")
LENGTH = struct.Struct(">I")


def exchange_row_values(row):
    require(len(row) == 60 and row[0] == b"EVENT_EXCHANGE", "native physical face row")
    return tuple(row[6:])


def comparison_columns(values):
    return values[6:14] + values[:1] + values[14:22] + values[1:2] + values[30:38]


def exchange_terms(row):
    terms = comparison_columns(tuple(map(exact, exchange_row_values(row))))
    return Face(terms[:9], terms[9:18], terms[18:])


def endpoint_cells(body):
    cells = {}
    for line in body.splitlines():
        if line.startswith(b"CELL "):
            words = line.split()
            require(len(words) == 40 and words[1] not in cells, "one final record per persistent owner")
            cells[words[1]] = tuple(words[2:12]), words[12:17], words[21:24]
    return cells


def file_pin(path):
    identity = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for body in iter(lambda: stream.read(1024 * 1024), b""):
            identity.update(body)
            size += len(body)
    return dict(sha256=identity.hexdigest(), bytes=size)


class PairWriter:
    def __init__(self, stream):
        self.stream = stream
        self.initial_sha256 = None

    def start(self, snapshot):
        self.initial_sha256 = sha(snapshot)
        self.stream.write(MAGIC)

    def interval(self, left, right, dt, rows):
        output = bytearray(INTERVAL.pack(left, right, dt, len(rows)))
        for row in rows:
            columns = comparison_columns(exchange_row_values(row))
            require(all(len(word) == 16 for word in columns), "complete binary64 exchange words")
            owner, peer = (bytes.fromhex(word.decode("ascii")) for word in row[1:3])
            require(all(len(raw) == 16 and raw.hex().encode() == word for raw, word in zip((owner, peer), row[1:3])),
                    "canonical C02 face owners")
            output.extend(FACE_KEY.pack(owner, peer, *map(int, row[3:6])))
            output.extend(bytes.fromhex(b"".join(columns).decode("ascii")))
        self.stream.write(output)

    def finish(self, snapshot):
        cells = b"".join(line for line in snapshot.splitlines(keepends=True) if line.startswith(b"CELL "))
        self.stream.write(LENGTH.pack(len(cells)))
        self.stream.write(cells)

    def identity(self, path, native):
        return dict(schema=SCHEMA, **file_pin(path), initial_snapshot_sha256=self.initial_sha256,
                    native_sha256=native["stdout_sha256"])


def take(stream, count):
    body = stream.read(count)
    require(len(body) == count, "short C02 pair records")
    return body


def records(path, native, review):
    """Read the exact comparison records authenticated by a complete checkpoint review."""
    pin = review["pair_records"]
    require(review["schema"] == "m2c-oblique-metric-checkpoint-review-v1" and pin["schema"] == SCHEMA
            and review["passed"] is True and review["case"] == native["case"]
            and native["returncode"] == 0 and native["timed_out"] is False
            and pin["native_sha256"] == review["raw_sha256"] == native["stdout_sha256"]
            and file_pin(path) == {key: pin[key] for key in ("bytes", "sha256")}, "original C02 pair-record bytes")
    case, clock = native["case"], review["clock"]
    level, steps, ticks = case["event_level"], review["intervals"], clock["ticks"]
    ledgers = review["ledgers"]
    require(steps == clock["counts"][str(level)] == len(ledgers) and steps > 0 and ticks > 0,
            "original reviewed clock and interval inventory")
    duration = Fraction(clock["duration"])
    require(duration > 0, "positive comparison duration")
    scales = tuple(map(Fraction, initial_scales(review["initial_gas"])))
    field = Fraction(math.hypot(1., AMPLITUDE))
    with gzip.open(path, "rb") as stream:
        require(take(stream, len(MAGIC)) == MAGIC, "C02 pair-record format")
        yield dict(level=level, initial=pin["initial_snapshot_sha256"], ticks=ticks, duration=duration,
                   intervals=steps, plan_sha256=clock["plan_sha256"], scales=scales + (field,) * 3 + (duration,))
        previous = 0
        for ledger in ledgers:
            left, right, weight, count = INTERVAL.unpack(take(stream, INTERVAL.size))
            require(left == previous < right <= ticks and (left, right) == (ledger["first"], ledger["last"])
                    and weight == float(duration * Fraction(right - left, ticks))
                    and count == ledger["stages"]["corrector"]["faces"] > 0, "original C02 interval and faces")
            faces = {}
            rows = take(stream, count * FACE.size)
            for owner, peer, x, y, z, *values in FACE.iter_unpack(rows):
                key = owner.hex(), peer.hex(), (x, y, z)
                require(key not in faces and all(map(math.isfinite, values)), "unique finite physical face")
                terms = tuple(map(Fraction, values))
                faces[key] = Face(terms[:9], terms[9:18], terms[18:])
            cells = {}
            if right == ticks:
                size, = LENGTH.unpack(take(stream, LENGTH.size))
                cells = endpoint_cells(take(stream, size))
                require(len(cells) == case["n"]**3, "complete comparison endpoint")
            previous = right
            yield Step(left, right, Fraction(weight), faces, cells)
        require(previous == ticks and not stream.read(1), "complete C02 pair-record inventory")
