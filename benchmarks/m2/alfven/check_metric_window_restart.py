"""Exercise the native certified-wave checkpoint and compare the resumed endpoint words."""
import gzip
from fractions import Fraction
import hashlib
from itertools import product
import json
from pathlib import Path
import struct
import subprocess
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def number(word):
    return struct.unpack(">d", bytes.fromhex(word.decode()))[0]


def catalog():
    points = (0.125, 0.4375, 0.8125)
    flow = (0.015625, 0.046875, -0.03125)
    rows = ["domain periodic 0 0 0 1 1 1"]
    for i, (x, y, z) in enumerate(product(range(3), repeat=3)):
        rows.append(f"cell {7:016x}{i:016x} {points[x]} {points[y]} {points[z]} "
                    f"0 0 0 {flow[y]} {flow[z]} {flow[x]} 0")
    return ("\n".join(rows) + "\n").encode()


def trace(path, checkpoint, level, ordinal, parent):
    with path.open("rb") as stream:
        require(stream.readline().split() ==
                [b"m2c-oblique-metric-event-checkpoint-v1", b"Travelling", b"27", b"4", b"128", str(level).encode()],
                "selected wave, geometry, resources and refinement")
        first = final = None
        clock = footer = begin = bound = plan = None
        witnesses = set()
        ticks = [0]
        increments = 0
        for line in stream:
            row = line.split()
            tag = row[0]
            if tag == b"SNAPSHOT":
                step, owners, faces = map(int, row[1:4])
                require(step == increments and owners == 27 and faces > 0, "native snapshot inventory")
                cells = [stream.readline() for _ in range(owners + 2 * faces)]
                require(sum(item.startswith(b"CELL ") for item in cells) == owners
                        and sum(item.startswith(b"POLYGON ") for item in cells) == 2 * faces
                        and stream.readline().split() == [b"END_SNAPSHOT", row[1]],
                        "all checkpoint endpoint cell and face words")
                final = (number(row[4]), b"".join(cells))
                if first is None:
                    first = final
            elif tag == b"EVENT_WINDOW_BEGIN":
                require(begin is None and row[1:] == [str(ordinal).encode(), parent.encode()],
                        "checkpoint ordinal and parent")
                begin = True
            elif tag == b"CLOCK":
                require(clock is None, "one clock per window")
                bits, stop = map(int, row[1:3])
                start, cfl, cap, duration = map(number, row[3:])
                require(10 <= bits <= 20 and stop == 1 << bits and first[0] == start
                        and 0 < duration <= min(cap, cfl), "absolute clock starts from the same state")
                clock = (bits, stop, start, cfl, cap, duration)
            elif tag == b"EVENT_PLAN":
                require(plan is None and len(row) == 3, "one event plan")
                plan = tuple(map(int, row[1:]))
            elif tag == b"EVENT_FACE":
                key = (tuple(row[1:8]), int(row[12]))
                position = Fraction(key[1], clock[1])
                elapsed = position * Fraction(clock[5])
                require(key not in witnesses and 0 < key[1] < clock[1]
                        and list(map(number, row[14:])) == [float(elapsed), float(Fraction(clock[2]) + elapsed)],
                        "unique compulsory face sample on the current absolute clock")
                witnesses.add(key)
            elif tag == b"EVENT_LEVEL" and int(row[1]) == level:
                require(bound is None, "one selected branch size")
                bound = int(row[2])
            elif tag == b"EVENT_STEP":
                bits, stop, start, cfl, cap, duration = clock
                count, last = int(row[3]), int(row[7])
                require(tuple(map(int, row[1:3])) == plan
                        and list(map(int, row[3:7])) == [bound, bits, stop, ticks[-1]]
                        and ticks[-1] < last <= stop and count >= 1 << level,
                        "gapless certified intervals at the selected refinement")
                elapsed = [Fraction(k, stop) * Fraction(duration) for k in (ticks[-1], last, last - ticks[-1])]
                require(list(map(number, row[10:])) == [cap, cfl, float(Fraction(start) + elapsed[0]),
                        float(Fraction(start) + elapsed[1]), float(elapsed[2]), .5 * float(elapsed[2])],
                        "exact represented start, end and stage weight")
                increments += 1
                ticks.append(last)
            elif tag == b"EVENT_WINDOW_END":
                require(footer is None, "single final-window receipt")
                footer = (int(row[1]), int(row[2]), number(row[3]))
            elif tag == b"EVENT_CHECKPOINT":
                require(stream.read(1) == b"" and row[1:] ==
                        [str(ordinal).encode(), str(len(checkpoint)).encode(), digest(checkpoint).encode()],
                        "checkpoint bytes agree with the final native receipt")
                break
        else:
            raise ValueError("checkpoint publication was not recorded")
    require(begin and ticks[-1] == clock[1] and increments == bound
            and footer == (increments, clock[1], final[0])
            and len(witnesses) == plan[0] and {tick for _, tick in witnesses} <= set(ticks)
            and checkpoint[:16] == b"OPENMHD-RESTART\0"
            and int.from_bytes(checkpoint[24:32], "little") == len(checkpoint) - 64
            and hashlib.sha256(checkpoint[:-32]).digest() == checkpoint[-32:],
            "complete sealed endpoint and every compulsory time")
    facts = dict(start=first[0], end=final[0], first=digest(first[1]), last=digest(final[1]),
                 steps=increments, compulsory_faces=len(witnesses), checkpoint=digest(checkpoint))
    return facts, first[1], final[1]


def run():
    case = json.loads(Path("control-input.json").read_bytes())
    program = gzip.decompress(Path("program.gz").read_bytes())
    require(digest(program) == case["binary"], "same executable as the REANA build")
    input_bytes = catalog()
    with tempfile.TemporaryDirectory(dir=".") as name:
        target = Path(name)
        binary = target / "m2c-alfven"
        binary.write_bytes(program)
        binary.chmod(0o700)
        mesh = target / "catalog.txt"
        mesh.write_bytes(input_bytes)
        results, boundaries = [], []
        checkpoints = [target / f"window-{i}.bin" for i in (1, 2)]
        parent = "-"
        for i, (mode, level) in enumerate((("metric-event-checkpoint", 10), ("metric-event-resume", 8))):
            argv = [str(binary), mode, "travelling", str(mesh), "4", "128", str(level)]
            if i:
                argv.append(str(checkpoints[i - 1]))
            argv.append(str(checkpoints[i]))
            raw = target / f"window-{i + 1}.txt"
            with raw.open("xb") as out:
                subprocess.run(argv, stdout=out, check=True, timeout=1080)
            state = checkpoints[i].read_bytes()
            result, before, after = trace(raw, state, level, i + 1, parent)
            boundaries.append((before, after))
            raw_hash = hashlib.sha256()
            with raw.open("rb") as raw_file:
                for block in iter(lambda: raw_file.read(1 << 20), b""):
                    raw_hash.update(block)
            result["raw"] = raw_hash.hexdigest()
            results.append(result)
            parent = result["checkpoint"]
        first, second = results
        previous, resumed = boundaries[0][1], boundaries[1][0]
        require(first["start"] == 0 < first["end"] == second["start"] < second["end"]
                and first["first"] != first["last"] == second["first"] != second["last"]
                and first["checkpoint"] != second["checkpoint"]
                and previous == resumed, "bit-identical physical handoff")
        for name, body in (("first-end.txt", previous), ("second-start.txt", resumed)):
            with Path(name).open("xb") as stream:
                stream.write(body)
        wrong = target / "unrelated.bin"
        attempt = subprocess.run(
            [str(binary), "metric-event-resume", "standing", str(mesh), "4", "128", "8",
             str(checkpoints[0]), str(wrong)], capture_output=True, timeout=120,
        )
        expected = b"checkpoint belongs to a different metric wave case"
        require(attempt.returncode == 1 and expected in attempt.stderr and not wrong.exists(),
                "reject an unrelated wave without creating a checkpoint")
        for path, target in zip(checkpoints, ("first.bin", "second.bin")):
            with Path(target).open("xb") as stream:
                stream.write(path.read_bytes())
    with Path("restart.json").open("x") as stream:
        json.dump(dict(schema="openmhd-c02-metric-window-restart-control-v1", case=case, passed=True,
                       catalog=digest(input_bytes), windows=results, unrelated_exit=attempt.returncode,
                       unrelated_stderr=digest(attempt.stderr)), stream, sort_keys=True, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    run()
