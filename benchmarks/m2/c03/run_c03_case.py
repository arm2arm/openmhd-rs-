"""Run one frozen C03 matrix row as a chain of native checkpointed segments.

    prepare  ROOT ID DRIVER [--targets FILE]   case.json and the initial export
    segment  ROOT ID DRIVER STEPS              the next segment; prints finished/continue
    stitch   ROOT ID [--targets FILE]          stitched.txt and stitched.json

Each row comes from ``freeze_v1.json``. Nothing here changes a limit, cap or
endpoint: a run either reaches the frozen endpoint and is stitched with the
physical review, or its failure is recorded. Run with ``benchmarks/m2/c03``,
``benchmarks/m2/alfven``, ``benchmarks/m2/advection``, ``scripts`` and
``reana`` on ``PYTHONPATH``.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

from review_initial import require


FREEZE = Path(__file__).with_name("freeze_v1.json")
OPTION = "--projected-initial-v1"
BOOSTS = {(2, -1, 0.5): "boost-b1", (10, 7, -3): "boost-b2"}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for body in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(body)
    return digest.hexdigest()


def matrix_row(identifier):
    rows = [row for row in json.loads(FREEZE.read_bytes())["matrix"] if row["id"] == identifier]
    require(len(rows) == 1, f"one frozen matrix row {identifier}")
    return rows[0]


def driver_motion(row):
    if row["motion"] == "fixed":
        require("boost" not in row and "frame" not in row, "fixed rows carry no frame")
        return "fixed"
    require(row["motion"] == "rigid", "registered C03 motion")
    if row.get("frame") == "rigid-mesh-rest-v1":
        require("boost" not in row, "a rest-frame row carries no boost")
        return "rigid-rest"
    require(row.get("frame") == "laboratory", "a boost is evolved in the laboratory frame")
    return BOOSTS[tuple(row["boost"])]


def driver_fixture(row):
    return f"{row['fixture']}:{row['field']}" if "field" in row else row["fixture"]


def end_word(row):
    text = repr(float(row["end_time"]))
    require(float(text) == row["end_time"], "exact frozen endpoint text")
    return text


def arguments(row):
    return [driver_fixture(row), str(row["n"]), str(row["threads"]), driver_motion(row), end_word(row),
            str(row["cap_count"])]


def prefix(targets):
    return [OPTION] if targets is None else [OPTION, "--targets", str(targets)]


def target_label(row, targets):
    if "field" not in row:
        require(targets is None, "only field advection takes F02 targets")
        return "-"
    require(targets is not None, "field advection requires its F02 targets")
    from review_c03_projected_initial import load_targets

    return load_targets(Path(targets), driver_fixture(row), row["n"])["label"]


def prepare(root, identifier, driver, targets):
    row = matrix_row(identifier)
    folder = Path(root) / identifier
    folder.mkdir(parents=True)
    case = dict(fixture=driver_fixture(row), n=row["n"], threads=row["threads"], motion=driver_motion(row),
                end=float(row["end_time"]), cap_count=row["cap_count"], audit=False,
                program_sha256=sha256_file(driver), profile="projected-initial-v1",
                targets=target_label(row, targets))
    result = subprocess.run([str(driver), *prefix(targets), "initial", case["fixture"], str(row["n"]),
                             str(row["threads"]), case["motion"]], capture_output=True)
    require(result.returncode == 0 and not result.stderr, f"initial export: {result.stderr[-400:]!r}")
    (folder / "initial.txt").write_bytes(result.stdout)
    write_json(folder / "case.json", case)
    write_json(folder / "row.json", row)


def segments(folder):
    found = sorted(folder.glob("seg-*.json"))
    require([p.name for p in found] == [f"seg-{i:03d}.json" for i in range(len(found))], "contiguous segments")
    return [json.loads(p.read_bytes()) for p in found]


def segment(root, identifier, driver, steps, targets):
    folder = Path(root) / identifier
    case = json.loads((folder / "case.json").read_bytes())
    row = matrix_row(identifier)
    require(sha256_file(driver) == case["program_sha256"], "the registered executable")
    done = segments(folder)
    require(not done or (done[-1]["returncode"] == 0 and not done[-1]["finished"]),
            "an unfinished chain whose last segment succeeded")
    index = len(done)
    stem = folder / f"seg-{index:03d}"
    out, err, state = (stem.with_suffix(suffix) for suffix in (".out", ".err", ".ckpt"))
    require(not any(p.exists() for p in (out, err, state)), "a fresh segment slot")
    common = arguments(row)
    if index == 0:
        command = [str(driver), *prefix(targets), "segment", *common, str(steps), str(state)]
    else:
        previous = folder / f"seg-{index - 1:03d}.ckpt"
        require(sha256_file(previous) == done[-1]["checkpoint_sha256"], "the recorded parent checkpoint")
        command = [str(driver), *prefix(targets), "resume", *common, str(steps), str(previous), str(state)]
    with out.open("xb") as stdout, err.open("xb") as stderr:
        code = subprocess.run(command, stdout=stdout, stderr=stderr).returncode
    receipt = err.read_bytes().decode("ascii", "replace").split()
    record = dict(index=index, command=command[1:], returncode=code)
    if code == 0:
        require(len(receipt) == 8 and receipt[0] == "C03_CHECKPOINT", "native checkpoint receipt")
        first, last, finished = map(int, receipt[1:4])
        record.update(first=first, last=last, finished=bool(finished),
                      time=struct.unpack(">d", bytes.fromhex(receipt[4]))[0],
                      checkpoint_bytes=int(receipt[5]), checkpoint_sha256=receipt[6], parent=receipt[7])
        require(sha256_file(state) == record["checkpoint_sha256"], "checkpoint bytes equal the receipt")
    write_json(stem.with_suffix(".json"), record)
    if code != 0:
        print("failed")
        sys.exit(code)
    print("finished" if record["finished"] else "continue")


def stitch_run(root, identifier, targets):
    """Stitch and physically review the chain; an unfinished chain is reviewed as a partial check."""
    from review_c03_projected_initial import load_targets
    from stitch_segments import stitch

    folder = Path(root) / identifier
    case = json.loads((folder / "case.json").read_bytes())
    done = segments(folder)
    require(done and all(row["returncode"] == 0 for row in done), "a successful segment chain")
    partial = not done[-1]["finished"]
    parts = [tuple(folder / f"seg-{i:03d}{s}" for s in (".out", ".err", ".ckpt")) for i in range(len(done))]
    loaded = None if targets is None else load_targets(Path(targets), case["fixture"], case["n"])
    require(loaded is None or loaded["label"] == case["targets"], "the case's F02 targets")
    name = f"partial-{len(done) - 1:03d}" if partial else "stitched"
    trace = folder / f"{name}.txt"
    try:
        report = stitch(case, parts, trace, initial=folder / "initial.txt", targets=loaded, partial=partial)
    except ValueError as failure:
        # A failed frozen check is a result: record it and stop the chain.
        write_json(folder / f"{name}-failure.json", dict(id=identifier, segments=len(done), check=str(failure)))
        print(json.dumps(dict(id=identifier, passed=False, check=str(failure)), sort_keys=True))
        sys.exit(3)
    if partial:
        trace.unlink()
    write_json(folder / f"{name}.json", report)
    stages = report["physical"]["stages"]
    print(json.dumps(dict(id=identifier, passed=report["physical"]["passed"], partial=partial,
                          steps=report["accepted_steps"], time=report["final_time"],
                          minimum_cfl_to_dt=stages["minimum_cfl_to_dt"], capped_steps=stages["capped_steps"],
                          minimum_density=stages["minimum_density"], minimum_pressure=stages["minimum_pressure"]),
                     sort_keys=True))


def write_json(path, value):
    with Path(path).open("x") as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("prepare", "segment", "stitch"))
    parser.add_argument("root", type=Path)
    parser.add_argument("id")
    parser.add_argument("driver", type=Path, nargs="?")
    parser.add_argument("steps", type=int, nargs="?")
    parser.add_argument("--targets", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        require(args.driver is not None and args.steps is None, "prepare ROOT ID DRIVER")
        prepare(args.root, args.id, args.driver, args.targets)
    elif args.action == "segment":
        require(args.driver is not None and args.steps is not None and args.steps > 0, "segment ROOT ID DRIVER STEPS")
        segment(args.root, args.id, args.driver, args.steps, args.targets)
    else:
        require(args.driver is None, "stitch ROOT ID")
        stitch_run(args.root, args.id, args.targets)


if __name__ == "__main__":
    main()
