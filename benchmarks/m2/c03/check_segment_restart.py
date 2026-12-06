"""Compare uninterrupted and restarted short C03 evolutions on the same binary."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from stitch_segments import stitch


FIXTURES = (("periodic-blast-v1", "0.0001220703125"), ("periodic-orszag-tang-v1", "0.001953125"))
MOTIONS = ("fixed", "rigid", "separable")


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pin(body):
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def invoke(driver, mode, args, suffix=()):
    return subprocess.run([driver, mode, *args, *map(str, suffix)], capture_output=True, timeout=120)


def success(result, label):
    require(result.returncode == 0, f"{label} exited {result.returncode}: {result.stderr[-300:]!r}")
    return result


def segment_record(result, state, first, last, finished, parent):
    fields = result.stderr.decode("ascii").split()
    identity = pin(state.read_bytes())
    require(len(fields) == 8 and fields[:4] == ["C03_CHECKPOINT", str(first), str(last), str(int(finished))]
            and fields[5:] == [str(identity["bytes"]), identity["sha256"], parent],
            "ordered checkpoint receipt and exact sealed bytes")
    time = struct.unpack(">d", bytes.fromhex(fields[4]))[0]
    return dict(first=first, last=last, finished=finished, time=time, checkpoint=identity, parent=parent)


def stitch_rejections(case, parts, folder):
    def altered(name, body):
        path = folder / name
        path.write_bytes(body)
        return path

    middle_trace, middle_log, middle_state = parts[1]
    changed = bytearray(middle_state.read_bytes())
    changed[len(changed) // 2] ^= 1
    damaged = altered("damaged-state.bin", changed)
    fields = middle_log.read_bytes().split()
    fields[6] = pin(changed)["sha256"].encode("ascii")
    damaged_log = altered("damaged-state.log", b" ".join(fields) + b"\n")
    fields[6] = pin(middle_state.read_bytes())["sha256"].encode("ascii")
    fields[-1] = b"f" * 64
    wrong_parent = altered("wrong-parent.log", b" ".join(fields) + b"\n")

    lines = middle_trace.read_bytes().splitlines()
    fields = lines[0].split()
    fields[9] = b"0" * 16
    lines[0] = b" ".join(fields)
    wrong_cfl = altered("wrong-cfl.txt", b"\n".join(lines) + b"\n")
    last_trace, last_log, last_state = parts[-1]
    no_end = altered("unclosed-snapshot.txt", last_trace.read_bytes().rsplit(b"\n", 2)[0] + b"\n")

    order_error = "continuous C03 segment order, completion and parent identity"
    candidates = (
        ("lost-middle", case, [parts[0], parts[2]], order_error),
        ("reordered", case, parts[::-1], order_error),
        ("unfinished", case, parts[:-1], order_error),
        ("wrong-parent", case, [parts[0], (middle_trace, wrong_parent, middle_state), parts[2]], order_error),
        ("damaged-seal", case, [parts[0], (middle_trace, damaged_log, damaged), parts[2]], "C03 checkpoint seal"),
        ("wrong-case", dict(case, motion="fixed"), parts, "checkpoint case, ordinal and actual time"),
        ("wrong-program", dict(case, program_sha256="0" * 64), parts, "checkpoint uses the registered executable"),
        ("wrong-clock", case, [parts[0], (wrong_cfl, middle_log, middle_state), parts[2]],
         "contiguous C03 stage clock and CFL limit"),
        ("unclosed-snapshot", case, [*parts[:-1], (no_end, last_log, last_state)], "missing C03 native trace record"),
    )
    output = folder / "rejected.txt"
    outcomes = {}
    for label, selection, pieces, message in candidates:
        try:
            stitch(selection, pieces, output)
        except ValueError as error:
            require(str(error) == message, f"{label} reached the intended stitch check: {error}")
        else:
            raise ValueError(f"{label} was accepted by stitch")
        require(not output.exists() and not list(folder.glob(".rejected.txt.*.partial")), "no partial C03 trace")
        outcomes[label] = message
    output.write_bytes(b"existing C03 trace\n")
    try:
        stitch(case, parts, output)
    except ValueError as error:
        require(str(error) == "C03 trace destination already exists", "no replacement")
        outcomes["existing"] = str(error)
    else:
        raise ValueError("stitch accepted an existing destination")
    require(output.read_bytes() == b"existing C03 trace\n", "preserved existing C03 trace")
    return outcomes


def physical_rejections(case, parts, initial, folder):
    first, last = parts[0][0], parts[-1][0]
    first_rows, last_rows = first.read_bytes().splitlines(), last.read_bytes().splitlines()
    endpoint = next(i for i, row in enumerate(last_rows) if row.startswith(b"CELL "))
    first_stage = next(i for i, row in enumerate(first_rows) if row.startswith(b"STAGE "))
    changed = folder / "altered-physical-trace.txt"
    output = folder / "rejected-physical.txt"
    combinations = (
        ("wrong-motion-header", 0, first_rows, 1, 5, 0.375, "same C03 model"),
        ("stage-projection", 0, first_rows, first_stage, 10, 2e-9, "C03 stage projection residual"),
        ("stage-gcl", 0, first_rows, first_stage, 11, 2e-12, "C03 stage geometric conservation residual"),
        ("stage-budget", 0, first_rows, first_stage, 15, 0.5, "C03 stage conservation budget"),
        ("stage-mean", 0, first_rows, first_stage, 20, 0.125, "C03 stage normalized mean field"),
        ("terminal-budget", len(parts)-1, last_rows, endpoint, 12, 0.25, "C03 terminal conservation budget"),
        ("terminal-volume", len(parts)-1, last_rows, endpoint, 11, 0.25, "C03 terminal unit-box volume"),
        ("terminal-mean", len(parts)-1, last_rows, endpoint, 21, 100., "C03 terminal normalized mean field"),
    )
    results = {}
    for label, part, rows, row_index, field, value, message in combinations:
        body = rows.copy()
        fields = body[row_index].split()
        fields[field] = struct.pack(">d", value).hex().encode()
        body[row_index] = b" ".join(fields)
        changed.write_bytes(b"\n".join(body) + b"\n")
        series = parts.copy()
        series[part] = (changed, *parts[part][1:])
        try:
            stitch(case, series, output, initial=initial)
        except ValueError as error:
            require(str(error).startswith(message), f"{label} reached the intended physical check: {error}")
            results[label] = str(error)
        else:
            raise ValueError(f"{label} passed the C03 physical review")
        require(not output.exists() and not list(folder.glob(".rejected-physical.txt.*.partial")),
                "failed physical checks leave no published trace")
    return results


def replay(driver, program, fixture, end, motion, audit, folder, *, initial=None):
    name = "audit" if audit else "evolve"
    prefix = "audit-" if audit else ""
    common = [fixture, "8", "2", motion, end, "4"]
    continued = [fixture, "8", "1", motion, end, "4"]
    direct = success(invoke(driver, name, common), "uninterrupted " + name)
    require(not direct.stderr, "ordinary evolution emits only its original trace")

    paths = [folder / f"part{index}.bin" for index in range(3)]
    logs = [success(invoke(driver, prefix + "segment", common, (1, paths[0])), "first segment")]
    for index, count in enumerate((2, 4), 1):
        command = invoke(driver, prefix + "resume", continued, (count, paths[index-1], paths[index]))
        logs.append(success(command, f"resume {index}"))

    receipts = []
    previous = "-"
    for log, path, (first, last, finished) in zip(logs, paths, ((0, 1, False), (1, 3, False), (3, 4, True))):
        receipt = segment_record(log, path, first, last, finished, previous)
        previous = receipt["checkpoint"]["sha256"]
        receipts.append(receipt)
    require(0 < receipts[0]["time"] < receipts[1]["time"] < receipts[2]["time"] == float(end),
            "strictly increasing accepted segment endpoints")
    joined = b"".join(log.stdout for log in logs)
    require(joined == direct.stdout, f"{fixture} {motion} {name} full trace after the restart")

    one_shot = folder / "continuous.bin"
    result = success(invoke(driver, prefix + "segment", common, (4, one_shot)), "single complete segment")
    single = segment_record(result, one_shot, 0, 4, True, "-")
    require(result.stdout == direct.stdout and single["checkpoint"] == receipts[-1]["checkpoint"],
            "restarted and uninterrupted checkpoint bytes and trace")

    parts = []
    for index, (log, state) in enumerate(zip(logs, paths)):
        trace = folder / f"part{index}.txt"
        stderr = folder / f"part{index}.log"
        trace.write_bytes(log.stdout)
        stderr.write_bytes(log.stderr)
        parts.append((trace, stderr, state))
    case = dict(fixture=fixture, n=8, threads=2, motion=motion, end=float(end),
                cap_count=4, audit=audit, program_sha256=program["sha256"])
    combined = folder / "combined.txt"
    stitched = stitch(case, parts, combined, initial=initial)
    require(combined.read_bytes() == direct.stdout and stitched["sha256"] == pin(joined)["sha256"]
            and stitched["bytes"] == len(joined) and stitched["accepted_steps"] == 4
            and stitched["final_time"] == float(end)
            and stitched["final_checkpoint_sha256"] == single["checkpoint"]["sha256"]
            and len(stitched["segments"]) == len(parts), "checked stitch matches the original native trace")
    negative_fixture = audit and motion == "separable" and fixture == FIXTURES[1][0]
    rejects = stitch_rejections(case, parts, folder) if negative_fixture else {}
    record = dict(trace=pin(joined), terminal=single["checkpoint"], segments=receipts,
                  stage_records=sum(line.startswith(b"STAGE ") for line in joined.splitlines()),
                  stitched=stitched, stitch_rejected=rejects)
    if initial is not None:
        physical = stitched["physical"]
        require(physical["passed"] is True and physical["stages"]["count"] == record["stage_records"]
                and physical["initial"]["sha256"] == pin(initial.read_bytes())["sha256"],
                "both physical stages of every step use the original initial export")
        if negative_fixture:
            record["physical_rejected"] = physical_rejections(case, parts, initial, folder)
    return record


def invalid_inputs(driver, directory):
    base = ["periodic-orszag-tang-v1", "8", "2", "separable", "0.001953125", "4"]
    parent, final, unused = (directory / name for name in ("origin.bin", "final.bin", "unused.bin"))
    success(invoke(driver, "segment", base, (1, parent)), "rejection fixture checkpoint")
    success(invoke(driver, "resume", base, (4, parent, final)), "rejection fixture endpoint")
    damaged = directory / "changed.bin"
    original = parent.read_bytes()
    body = bytearray(original)
    body[len(body)//2] ^= 1
    damaged.write_bytes(body)
    cases = {}
    for index, value, label in ((0, "periodic-blast-v1", "fixture"), (1, "16", "resolution"),
                                (3, "rigid", "motion"), (4, "0.00390625", "endpoint"), (5, "8", "cap")):
        changed = base.copy()
        changed[index] = value
        cases[label] = ("resume", changed, (1, parent, unused), "different C03 evolution case")
    cases.update(
        audit=("audit-resume", base, (1, parent, unused), "different C03 evolution case"),
        terminal=("resume", base, (1, final, unused), "before the requested endpoint"),
        corrupt=("resume", base, (1, damaged, unused), "restart SHA-256 mismatch"),
        existing=("segment", base, (1, parent), "checkpoint destination already exists"),
        zero=("segment", base, (0, unused), "positive step count"),
    )
    outcomes = {}
    for label, (mode, args, extra, message) in cases.items():
        result = invoke(driver, mode, args, extra)
        require(result.returncode == 1 and message.encode() in result.stderr and not result.stdout
                and not unused.exists() and parent.read_bytes() == original,
                "failed closed for " + label)
        outcomes[label] = dict(returncode=result.returncode, rejection=message)
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("prior_cartesian", type=Path)
    parser.add_argument("prior_separable", type=Path)
    parser.add_argument("--physical", action="store_true", help="check the stages and final cell integrals")
    args = parser.parse_args()
    driver = args.driver.resolve(strict=True)
    program = pin(driver.read_bytes())
    records = []
    for fixture, end in FIXTURES:
        for motion in MOTIONS:
            for audit in (False, True):
                with tempfile.TemporaryDirectory() as work:
                    work = Path(work)
                    initial = args.prior_cartesian / f"{fixture}.initial" if args.physical else None
                    initial_threads = 2
                    if args.physical and fixture == FIXTURES[1][0] and motion == "rigid" and not audit:
                        different_team = success(subprocess.run([driver, fixture, "8", "1"], capture_output=True,
                                                 timeout=120), "one-thread initial fixture")
                        tag, _, body = different_team.stdout.partition(b"\n")
                        require(not different_team.stderr and tag.split() ==
                                [b"openmhd-c03-cartesian-initial-v1", fixture.encode(), b"8", b"1", b"512"]
                                and body == initial.read_bytes().partition(b"\n")[2],
                                "one-thread initial export has the same material and field records")
                        initial = work / "one-thread.initial"
                        initial.write_bytes(different_team.stdout)
                        initial_threads = 1
                    record = replay(driver, program, fixture, end, motion, audit, work, initial=initial)
                    if initial is not None:
                        record["initial_threads"] = initial_threads
                prior = None
                if motion == "separable":
                    suffix = "audit" if audit else "evolution"
                    prior = args.prior_separable / f"{fixture}.{suffix}"
                elif not audit:
                    prior = args.prior_cartesian / f"{fixture}.{motion}.trace"
                if prior is not None:
                    require(pin(prior.read_bytes()) == record["trace"], "unchanged archived trace")
                records.append(dict(fixture=fixture, motion=motion, audit=audit,
                                    previously_archived=prior is not None, **record))
    with tempfile.TemporaryDirectory() as work:
        negatives = invalid_inputs(driver, Path(work))
    print(json.dumps(dict(schema="openmhd-c03-cartesian-segment-controls-v1", driver=program,
                          records=records, rejected=negatives, whole_C03=False),
                     sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
