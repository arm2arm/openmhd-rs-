"""Compare uninterrupted and restarted short C03 evolutions on the same binary."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile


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


def replay(driver, fixture, end, motion, audit, folder):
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
    return dict(trace=pin(joined), terminal=single["checkpoint"], segments=receipts,
                stage_records=sum(line.startswith(b"STAGE ") for line in joined.splitlines()))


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
    args = parser.parse_args()
    driver = args.driver.resolve(strict=True)
    records = []
    for fixture, end in FIXTURES:
        for motion in MOTIONS:
            for audit in (False, True):
                with tempfile.TemporaryDirectory() as work:
                    record = replay(driver, fixture, end, motion, audit, Path(work))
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
    print(json.dumps(dict(schema="openmhd-c03-cartesian-segment-controls-v1", driver=pin(driver.read_bytes()),
                          records=records, rejected=negatives, whole_C03=False),
                     sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
