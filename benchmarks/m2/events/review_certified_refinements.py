"""Independently replay three certified S20 coupled branches and compare their exchanges."""

import argparse
import gzip
import hashlib
import json
import math
from contextlib import ExitStack
from fractions import Fraction as F
from pathlib import Path
from tempfile import TemporaryDirectory

import review_contact_path as contact
from compare_coupled_branches import ABSENT, ExchangeDifference, Face, Step, end_difference, exact
from review_coupled_branch import audit_interval, contact_area, lift
from review_event_initial import inspect as inspect_initial, number, require

LEVELS = (8, 9, 10)


def face_key(row):
    lo, hi, *image = row
    image = tuple(map(int, image))
    require(lo <= hi and (lo != hi or any(image)), "canonical lifted face")
    return lo, hi, image


def read_clock(line, duration, owners):
    header = line().split()
    require(len(header) == 4 and header[0] == b"CERTIFIED_CLOCK", "candidate clock header")
    bits, ticks, count = map(int, header[1:])
    require(10 <= bits <= 20 and ticks == 1 << bits and count > 0, "certified clock inventory")
    by_tick, by_face = {}, {}
    for _ in range(count):
        row = line().split()
        require(len(row) == 11 and row[0] == b"CLOCK_WITNESS", "witness row")
        key = face_key(row[1:6])
        component, tick, rejected = map(int, row[6:9])
        require(
            key[0] in owners and key[1] in owners
            and component == len(by_face.get(key, ()))
            and 0 < tick < ticks and rejected >= 0
            and tuple(map(exact, row[9:])) == (contact.rounded(duration * F(tick, ticks)),) * 2,
            "original component and rounded physical clock",
        )
        times = by_face.setdefault(key, [])
        require(not times or times[-1] < tick, "distinct ordered component witnesses")
        times.append(tick)
        by_tick.setdefault(tick, set()).add(key)
    return ticks, by_tick, by_face


def read_windows(line, by_face, ticks, duration):
    """Match the branch's certified outer windows to its original witness list."""
    windows = []
    for key, times in by_face.items():
        for component, tick in enumerate(times):
            row = line().split()
            require(len(row) == 12 and row[0] == b"REFINEMENT_WINDOW"
                    and face_key(row[1:6]) == key and int(row[6]) == component,
                    "same face and component in refinement window")
            bits, a, b, c, d = map(int, row[7:])
            require(1 <= bits <= 60 and 0 <= a <= b < c <= d <= 1 << bits,
                    "ordered component enclosures")
            unit = 1 << bits
            width = max(b - a, d - c)
            require(width <= 1 and width * 10**10 <= unit and width * 10**8 <= c - b,
                    "registered component width and clock uncertainty")
            tag = F(tick, ticks)
            elapsed_tag = contact.rounded(tag * duration) / duration
            require(all(F(a, unit) < q < F(d, unit) for q in (tag, elapsed_tag)),
                    "physical witness belongs to the reported outer window")
            left, right = a * ticks // unit, -(-d * ticks // unit)
            windows.append((left, right))
    return windows


def refinement_knots(ticks, level, witnesses, windows):
    """Reconstruct the physical grid using integer clock bounds and guards."""
    uniform = ticks >> level
    knots = set(range(0, ticks + 1, uniform)) | witnesses.keys()
    for left, right in windows:
        if left == 0 and right == ticks:
            continue
        bins = 32 * 2 ** (level - 8)
        stride = uniform
        while stride > 1 and bins * stride > right - left:
            stride //= 2
        knots.update((left, right))
        knots.update(range(left + (-left % stride), right, stride))
    return sorted(knots)


def digesting_reader(stream, digest):
    def line():
        raw = stream.readline()
        digest.update(raw)
        return raw
    return line


def read_initial_clock(line, literal, initial_stdout):
    initial = b"".join(line() for _ in range(72))
    require(hashlib.sha256(initial).hexdigest() == initial_stdout, "initial state from original run")
    inspect_initial(literal, initial)
    owners = {r.split()[1] for r in initial.splitlines()[2:-1]}
    duration = contact.word_number(literal["dt"])
    ticks, by_tick, by_face = read_clock(line, duration, owners)
    return initial, ticks, by_tick, by_face


def write_intervals(line, outputs):
    """Keep each level's intervals in order when the native writer interleaves them."""
    markers = {f"REFINEMENT_STEP {level}\n".encode(): output for level, output in outputs.items()}
    row = line()
    while row.startswith(b"REFINEMENT_STEP "):
        require(row in markers, "stream contains an unselected refinement level")
        branch = markers[row]
        row = line()
        require(row.startswith(b"INTERVAL "), "refinement marker must introduce an interval")
        branch.write(row)
        row = line()
        while row.startswith((b"STAGE ", b"CELL ", b"FACE ")):
            branch.write(row)
            row = line()
    return row


def split_trace(stream, paths, literal, pins):
    """Check the acquired bytes and retain one sequential file per level."""
    digest = hashlib.sha256()
    line = digesting_reader(stream, digest)
    initial, ticks, by_tick, by_face = read_initial_clock(line, literal, pins["initial_stdout"])
    require(digest.hexdigest() == pins["calibration_stdout"], "same previously measured clock and witnesses")
    windows = read_windows(line, by_face, ticks, contact.word_number(literal["dt"]))
    with ExitStack() as cleanup:
        outputs = {level: cleanup.enter_context(path.open("xb")) for level, path in zip(LEVELS, paths)}
        row = write_intervals(line, outputs)
    footer = [row.split()]
    footer.extend(line().split() for _ in range(7))
    require(not line() and digest.hexdigest() == pins["stdout"], "whole original candidate output")
    return initial, ticks, by_tick, by_face, windows, footer


def read_level(stream, path, level, literal, pins):
    digest = hashlib.sha256()
    line = digesting_reader(stream, digest)
    initial, ticks, witnesses, by_face = read_initial_clock(line, literal, pins["initial_stdout"])
    windows = read_windows(line, by_face, ticks, contact.word_number(literal["dt"]))
    require(digest.hexdigest() == pins["guarded_prefix_stdout"], "same reviewed guarded clock and windows")
    with path.open("xb") as output:
        footer = write_intervals(line, {level: output}).split()
    require(not line() and digest.hexdigest() == pins["branches"][str(level)]["stdout"],
            "whole acquired single-level trace")
    return (initial, ticks, witnesses, by_face, windows), footer


def interval_header(row, left, right, tick_length, prior_epoch):
    words = row.split()
    require(
        len(words) == 11 and words[0] == b"INTERVAL" and tuple(map(int, words[1:3])) == (left, right),
        "exact candidate-owned time partition",
    )
    old_epoch, epoch = map(int, words[3:5])
    require(epoch != old_epoch and (prior_epoch is None or prior_epoch == old_epoch), "connected geometry epochs")
    a, b = [contact.rounded(tick_length * t) for t in (left, right)]
    h = contact.rounded(tick_length * (right - left))
    require(h > 0 and tuple(map(exact, words[5:])) == (a, b, a, b, h, h / 2), "actual Heun stamps and weights")
    return epoch, h


def endpoint_words(block):
    """Select the conserved, magnetic and exact geometry words used by the independent reducer."""
    cells, faces, sweeps = {}, {}, {}
    for row in block:
        if row[0] == b"CELL":
            # Keep windings, generator/centroid words and volume distinct from the state.
            cells[row[2]] = (tuple(row[3:13]), tuple(row[25:30]), tuple(row[34:37]))
        elif row[0] == b"FACE":
            key = face_key(row[3:8])
            faces[key] = Face(
                tuple(map(exact, row[14:22])) + (exact(row[8]),),
                tuple(map(exact, row[22:30])) + (exact(row[9]),),
                tuple(map(exact, row[38:46])),
            )
            sweeps[key] = exact(row[13])
    return cells, faces, sweeps


def check_witnesses(faces, required, left, right):
    for tick, stage in ((left, "old"), (right, "predicted")):
        for key in required.get(tick, ()):
            require(getattr(faces.get(key, ABSENT), stage)[-1] > 0, "compulsory actual positive Heun face")


def replay_branch(path, knots, initial, literal, tick_length, witnesses, de, report):
    lines = initial.decode("ascii").splitlines()
    scale = lines[1].split()
    bscale = number(scale[4])
    gas_scales = [number(word) for word in scale[5:]]
    prm = {k: number(word) for k, word in literal["field_parameters"].items()}
    bmean = [prm["b" + axis] for axis in "xyz"]
    old = {}
    for row in map(str.split, lines[2:-1]):
        values = list(map(number, row[2:]))
        old[row[1]] = dict(v=values[9], q=values[10:15], b=values[19:22])
    q0 = [math.fsum(cell["q"][k] for cell in old.values()) for k in range(5)]
    owners = [site["id"] for site in literal["sites"]]
    area_squared = contact_area(lift(literal, F(0)))
    de_names = de[0].decode("ascii"), de[1].decode("ascii"), de[2]
    metrics = [0.0, 0.0, 0.0]
    max_correction = F(0)
    de_area_time = F(0)
    de_area_clock_bound = F(0)
    epoch, previous_areas = None, None
    with path.open("rb") as source:
        header = source.readline()
        for left, right in zip(knots, knots[1:]):
            epoch, h = interval_header(header, left, right, tick_length, epoch)
            block = []
            header = source.readline()
            while header and not header.startswith(b"INTERVAL "):
                block.append(header.split())
                header = source.readline()
            points = lift(literal, tick_length * right)
            next_area_squared = contact_area(points)
            next_state, previous_areas, _, errors = audit_interval(
                [[word.decode("ascii") for word in row] for row in block],
                old, previous_areas, q0, gas_scales, prm["gamma"], bmean, bscale,
                de_names, dict(zip(owners, points)), (area_squared, next_area_squared),
                float(h), left, right,
            )
            cells, faces, sweeps = endpoint_words(block)
            check_witnesses(faces, witnesses, left, right)
            for (a, b, _), sweep in sweeps.items():
                lo, hi = a.decode("ascii"), b.decode("ascii")
                volume = min(old[lo]["v"], old[hi]["v"], next_state[lo]["v"], next_state[hi]["v"])
                max_correction = max(max_correction, abs(sweep) / F.from_float(volume))
            face = faces.get(de, ABSENT)
            mean_area = (face.old[-1] + face.predicted[-1]) / 2
            de_area_time += h * mean_area
            de_area_clock_bound += abs(h - tick_length * (right - left)) * mean_area
            old, area_squared = next_state, next_area_squared
            metrics = list(map(max, metrics, errors))
            yield Step(left, right, h, faces, cells)
        require(not header, "entire branch clock replayed")
    report.update(
        intervals=len(knots) - 1, end_tick=knots[-1],
        max_scaled_face_exchange_error=metrics[0], max_relative_volume_error=metrics[1],
        max_scaled_cell_reconstruction_error=metrics[2], max_relative_corrector_sweep=max_correction,
        de_area_time=de_area_time, de_area_clock_bound=de_area_clock_bound,
    )


def compare_three(streams, scales, tick_length):
    """Consume each level once while integrating both adjacent pairs on the finer bins."""
    coarse, middle, fine = streams
    a, b = next(coarse), next(middle)
    accumulators = [ExchangeDifference(scales, tick_length) for _ in range(2)]
    end = 0
    for c in fine:
        require(c.left == end, "continuous finest clock")
        if c.left == a.right:
            a = next(coarse)
        if c.left == b.right:
            b = next(middle)
        if c.left == b.left:
            accumulators[0].add_bin(a, b)
        accumulators[1].add_bin(b, c)
        end = c.right
    require(end > 0 and a.right == b.right == end and next(coarse, None) is None
            and next(middle, None) is None, "three complete common endpoints")
    pairs = []
    for before, after, acc in zip((a, b), (b, c), accumulators):
        require(
            {key: f.predicted[-1] for key, f in before.faces.items() if f.predicted[-1]}
            == {key: f.predicted[-1] for key, f in after.faces.items() if f.predicted[-1]},
            "same final face area words",
        )
        pairs.append(dict(exchanges=acc.finish(), state=end_difference(before.cells, after.cells, scales)))
    return pairs


def check_branch_footer(level, row, measured):
    require(
        len(row) == 9 and row[0] == b"REFINEMENT_LEVEL"
        and list(map(int, row[1:4])) == [level, measured["intervals"], measured["end_tick"]],
        "same native terminal branch claims",
    )
    density, pressure, gcl, normal, mean = map(exact, row[4:])
    require(density > 0 and pressure > 0 and 0 <= gcl <= F(1, 10**12)
            and 0 <= normal <= F(1, 10**9) and 0 <= mean <= F(1, 10**9),
            "native stage bounds")


def check_footer(rows, metrics, pairs):
    for level, row in zip(LEVELS, rows[:3]):
        check_branch_footer(level, row, metrics[level])
    decisions = []
    for i, (exchange, state) in enumerate(zip(rows[3:7:2], rows[4:7:2])):
        low, high = map(str, LEVELS[i:i + 2])
        bounds = [low.encode(), high.encode()]
        require(
            len(exchange) == 55 and exchange[:3] == [b"REFINEMENT_EXCHANGE", *bounds]
            and int(exchange[3]) == pairs[i]["exchanges"]["counts"]["face_bins"]
            and all(exact(x) >= 0 for x in exchange[4:]),
            "same complete native face-bin census",
        )
        require(len(state) == 22 and state[:3] == [b"REFINEMENT_ENDPOINT", *bounds]
                and state[3] in (b"0", b"1") and all(exact(x) >= 0 for x in state[4:]),
                "same native endpoint pair")
        decisions.append(state[3] == b"1")
    require(rows[7] == [b"REFINEMENT_VERDICT", b"1" if all(decisions) else b"0"],
            "native verdict agrees with its pairs")
    return decisions


def independent_de(literal, roots, by_face, duration, ticks):
    sites = literal["sites"]
    de = sites[3]["id"].encode(), sites[4]["id"].encode(), (0, 0, 0)
    _, b, c, _ = roots
    velocity = [tuple(map(contact.word_number, s["velocity"])) for s in sites]
    contact.roots_and_knots(["CLOCK", "48", "20", *map(str, roots)], lift(literal, F(0)), velocity, duration)
    de_ticks = by_face.get(de, ())
    require(len(de_ticks) == 1, "one independently bracketed D–E component")
    exact_tag = F(de_ticks[0], ticks)
    elapsed_tag = contact.rounded(duration * exact_tag) / duration
    require(
        all(F(b, 1 << 48) < t < F(c, 1 << 48) for t in (exact_tag, elapsed_tag))
        and contact_area(lift(literal, duration * exact_tag)) > 0,
        "independent interior D–E witness",
    )
    return de


def read_schedules(line, ticks, witnesses, windows):
    summary = {}
    previous = set()
    for level in LEVELS:
        knots = refinement_knots(ticks, level, witnesses, windows)
        require(previous <= set(knots), "three nested physical schedules")
        row = line().split()
        require(row == [b"REFINEMENT_SCHEDULE", *map(lambda x: str(x).encode(), (level, len(knots) - 1, ticks))],
                "native schedule equals independently reconstructed clock")
        gaps = [b - a for a, b in zip(knots, knots[1:])]
        summary[level] = dict(intervals=len(gaps), smallest_gap=min(gaps), largest_gap=max(gaps))
        previous = set(knots)
    return summary


def inspect_clock(stream, literal, pins):
    digest = hashlib.sha256()
    line = digesting_reader(stream, digest)
    _, ticks, witnesses, by_face = read_initial_clock(line, literal, pins["initial_stdout"])
    clock_sha256 = digest.hexdigest()
    duration = contact.word_number(literal["dt"])
    windows = read_windows(line, by_face, ticks, duration)
    guarded_prefix = digest.hexdigest()
    schedules = read_schedules(line, ticks, witnesses, windows)
    require(not line() and digest.hexdigest() == pins["stdout"], "whole original guarded clock output")
    de = independent_de(literal, pins["de_roots_48"], by_face, duration, ticks)
    return dict(
        schema="m2c-certified-clock-replay-v1", origins=pins, ticks=ticks,
        inherited_clock_stdout=clock_sha256, guarded_prefix_stdout=guarded_prefix,
        schedules=schedules, de_tick=by_face[de][0],
        declared_components=sum(map(len, by_face.values())), guarded_components=sum(w != (0, ticks) for w in windows),
        planning_replay_passed=True,
    )


def reduce_levels(paths, clock, literal, pins):
    initial, ticks, witnesses, by_face, windows = clock
    duration = contact.word_number(literal["dt"])
    de = independent_de(literal, pins["de_roots_48"], by_face, duration, ticks)
    words = initial.splitlines()[1].split()
    scales = tuple(map(exact, words[5:])) + (exact(words[4]),) * 3 + (duration,)
    metrics = {level: {} for level in LEVELS}
    branches = [
        replay_branch(
            path, refinement_knots(ticks, level, witnesses, windows),
            initial, literal, duration / ticks, witnesses, de, metrics[level],
        )
        for path, level in zip(paths, LEVELS)
    ]
    pairs = compare_three(branches, scales, duration / ticks)
    comparisons = [pair["exchanges"]["within_pair_tolerance"] and pair["state"]["within_pair_tolerance"]
                   for pair in pairs]
    correction = metrics[LEVELS[-1]]["max_relative_corrector_sweep"] <= F(1, 10000)
    return dict(
        origins=pins, levels=metrics, pairs=pairs,
        ticks=ticks, declared_witness_components=sum(map(len, by_face.values())),
        guarded_components=sum(w != (0, ticks) for w in windows),
        declared_witnesses_replayed=True,
        independent_pair_decisions=comparisons, finest_corrector_sweep_passed=correction,
        complete_paired_stage_replay_passed=all(comparisons) and correction,
    )


def inspect(stream, literal, pins):
    with TemporaryDirectory() as work:
        paths = [Path(work) / f"{level}.log" for level in LEVELS]
        *clock, footer = split_trace(stream, paths, literal, pins)
        result = reduce_levels(paths, clock, literal, pins)
    native = check_footer(footer, result["levels"], result["pairs"])
    result["schema"] = "m2c-certified-refinement-replay-v1"
    result["native_pair_decisions"] = native
    result["complete_paired_stage_replay_passed"] &= all(native)
    return result


def inspect_separate(packet, literal, pins):
    origins = pins["branches"]
    require(set(origins) == {str(level) for level in LEVELS}, "exact three acquired refinement levels")
    require(len({case["native"] for case in origins.values()}) == len(LEVELS)
            and all(case["source"] == pins["source"] and case["binary"] == pins["binary"]
                    for case in origins.values()),
            "distinct native workflows from one pinned executable")
    with TemporaryDirectory() as work:
        paths = [Path(work) / f"{level}.log" for level in LEVELS]
        footers = {}
        original = None
        for level, path in zip(LEVELS, paths):
            with gzip.open(packet / f"native-{level}.gz", "rb") as stream:
                clock, footers[level] = read_level(stream, path, level, literal, pins)
            require(original is None or original == clock, "matching original guarded branch inputs")
            original = clock
        result = reduce_levels(paths, original, literal, pins)
    for level, row in footers.items():
        check_branch_footer(level, row, result["levels"][level])
    return dict(schema="m2c-certified-separate-refinement-replay-v1", **result)


def inspect_level(packet, literal, pins, level):
    """Audit each completed history before its adjacent levels are available."""
    origin, = pins["branches"].values()
    require(set(pins["branches"]) == {str(level)}
            and origin["source"] == pins["source"] and origin["binary"] == pins["binary"],
            "exact acquired single-level selection")
    duration = contact.word_number(literal["dt"])
    with TemporaryDirectory() as work:
        path = Path(work) / f"{level}.log"
        with gzip.open(packet / f"native-{level}.gz", "rb") as stream:
            clock, footer = read_level(stream, path, level, literal, pins)
        initial, ticks, witnesses, by_face, windows = clock
        de = independent_de(literal, pins["de_roots_48"], by_face, duration, ticks)
        measured = {}
        knots = refinement_knots(ticks, level, witnesses, windows)
        for _ in replay_branch(path, knots, initial, literal, duration / ticks, witnesses, de, measured):
            pass
    check_branch_footer(level, footer, measured)
    return dict(schema="m2c-certified-single-refinement-replay-v1", origins=pins, level=level,
                ticks=ticks, declared_witness_components=sum(map(len, by_face.values())),
                guarded_components=sum(w != (0, ticks) for w in windows),
                measured=measured, complete_stage_replay_passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--clock", action="store_true")
    mode.add_argument("--separate-levels", action="store_true")
    mode.add_argument("--level", type=int, choices=LEVELS)
    args = parser.parse_args()
    pins = json.loads((args.packet / "origins.json").read_bytes())
    selection = (args.packet / "selection.json").read_bytes()
    require(hashlib.sha256(selection).hexdigest() == pins["selection_sha256"], "original literal selection")
    literal = json.loads(selection)["literal"]
    if args.separate_levels:
        result = inspect_separate(args.packet, literal, pins)
    elif args.level:
        result = inspect_level(args.packet, literal, pins, args.level)
    else:
        with gzip.open(args.packet / "native.gz", "rb") as stream:
            replay = inspect_clock if args.clock else inspect
            result = replay(stream, literal, pins)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, sort_keys=True, indent=2, default=str, allow_nan=False)
        output.write("\n")


if __name__ == "__main__":
    main()
