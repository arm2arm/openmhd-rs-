"""Phase 0 controls of the frozen C03 profile at 8^3 on one executable.

For each fixture and frame this checks the independent initial-state review,
that a restarted segment chain reproduces the uninterrupted trace and final
checkpoint byte for byte, and that the stitched chain passes the frozen stage
budgets with a binding cap. The fixed blast must also equal the reviewed
default-profile initial cells byte for byte, and mismatched inputs must fail
closed. Run with ``benchmarks/m2/c03``, ``benchmarks/m2/alfven``,
``benchmarks/m2/advection``, ``scripts`` and ``reana`` on ``PYTHONPATH``.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tempfile

from review_c03_projected_initial import ADVECTION, MOTIONS, load_targets, read_projected_initial
from review_evolution import RawLines
from stitch_segments import stitch


OPTION = "--projected-initial-v1"
# Short endpoints at which the frozen cap of four steps binds at 8^3.
FIXTURES = (("periodic-blast-v1", "0.0001220703125"), ("periodic-orszag-tang-v1", "0.001953125"),
            ("c03-field-advection-v1:sphere", "0.0078125"), ("c03-field-advection-v1:tube_z", "0.0078125"))


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pin(body):
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def invoke(driver, prefix, mode, args, suffix=()):
    return subprocess.run([driver, *prefix, mode, *map(str, args), *map(str, suffix)], capture_output=True, timeout=600)


def success(result, label):
    require(result.returncode == 0, f"{label} exited {result.returncode}: {result.stderr[-300:]!r}")
    return result


def receipt(result, state, first, last, finished, parent):
    fields = result.stderr.decode("ascii").split()
    identity = pin(state.read_bytes())
    require(len(fields) == 8 and fields[:4] == ["C03_CHECKPOINT", str(first), str(last), str(int(finished))]
            and fields[5:] == [str(identity["bytes"]), identity["sha256"], parent],
            "ordered checkpoint receipt and exact sealed bytes")
    time = struct.unpack(">d", bytes.fromhex(fields[4]))[0]
    return dict(first=first, last=last, finished=finished, time=time, checkpoint=identity, parent=parent)


def control(driver, program, fixture, end, motion, targets, folder):
    prefix = [OPTION] if targets is None else [OPTION, "--targets", str(targets["path"])]
    initial = folder / "initial.txt"
    exported = success(invoke(driver, prefix, "initial", [fixture, "8", "2", motion]), "initial export")
    require(not exported.stderr, "initial export writes only stdout")
    initial.write_bytes(exported.stdout)
    with initial.open("rb") as stream:
        raw = RawLines(stream)
        review = read_projected_initial(raw, fixture, 8, motion, targets=targets, threads=2)
        require(not raw.line(), "closed projected export")

    common = [fixture, "8", "2", motion, end, "4"]
    continued = [fixture, "8", "1", motion, end, "4"]
    direct = success(invoke(driver, prefix, "evolve", common), "uninterrupted evolution")
    require(not direct.stderr, "ordinary evolution emits only its trace")
    paths = [folder / f"part{index}.bin" for index in range(3)]
    logs = [success(invoke(driver, prefix, "segment", common, (1, paths[0])), "first segment")]
    for index, count in enumerate((2, 1), 1):
        logs.append(success(invoke(driver, prefix, "resume", continued, (count, paths[index - 1], paths[index])),
                            f"resume {index}"))
    receipts, previous = [], "-"
    for log, path, (first, last, finished) in zip(logs, paths, ((0, 1, False), (1, 3, False), (3, 4, True))):
        record = receipt(log, path, first, last, finished, previous)
        previous = record["checkpoint"]["sha256"]
        receipts.append(record)
    joined = b"".join(log.stdout for log in logs)
    require(joined == direct.stdout and receipts[-1]["time"] == float(end), "restarted trace equals the direct one")
    one_shot = folder / "single.bin"
    single = success(invoke(driver, prefix, "segment", common, (4, one_shot)), "single complete segment")
    require(single.stdout == direct.stdout
            and receipt(single, one_shot, 0, 4, True, "-")["checkpoint"] == receipts[-1]["checkpoint"],
            "restarted and uninterrupted final checkpoint bytes")
    parts = []
    for index, (log, state) in enumerate(zip(logs, paths)):
        trace, stderr = folder / f"part{index}.txt", folder / f"part{index}.log"
        trace.write_bytes(log.stdout)
        stderr.write_bytes(log.stderr)
        parts.append((trace, stderr, state))
    case = dict(fixture=fixture, n=8, threads=2, motion=motion, end=float(end), cap_count=4, audit=False,
                program_sha256=program["sha256"], profile="projected-initial-v1",
                targets="-" if targets is None else targets["label"])
    stitched = stitch(case, parts, folder / "combined.txt", initial=initial, targets=targets)
    physical = stitched["physical"]
    require(stitched["sha256"] == pin(joined)["sha256"] and stitched["accepted_steps"] == 4
            and physical["passed"] and physical["stages"]["capped_steps"] == 4
            and physical["stages"]["minimum_cfl_to_dt"] >= 1.25, "stitched budgets with a binding cap")
    return dict(initial=pin(exported.stdout), initial_review=review, trace=pin(joined), segments=receipts,
                stitched={key: value for key, value in stitched.items() if key != "case"}, case=case)


def altered_targets(source, folder):
    """The same field and mesh with one target word moved by one ulp, and a non-canonical copy."""
    lines = source.read_bytes().split(b"\n")
    words = lines[1].split(b" ")
    words[-1] = f"{int(words[-1], 16) + 1:016x}".encode()
    moved = folder / "moved-targets.txt"
    moved.write_bytes(b"\n".join([lines[0], b" ".join(words), *lines[2:]]))
    words[-1] = words[-1].upper() if words[-1].upper() != words[-1] else b"+" + words[-1][1:]
    uppercase = folder / "noncanonical-targets.txt"
    uppercase.write_bytes(b"\n".join([lines[0], b" ".join(words), *lines[2:]]))
    return moved, uppercase


def rejections(driver, targets, folder):
    sphere = targets["c03-field-advection-v1:sphere"]
    tube = targets["c03-field-advection-v1:tube_z"]
    state = folder / "origin.bin"
    base = ["periodic-orszag-tang-v1", "8", "2", "fixed", "0.001953125", "4"]
    success(invoke(driver, [OPTION], "segment", base, (1, state)), "rejection fixture checkpoint")
    advected = folder / "sphere.bin"
    sphere_case = ["c03-field-advection-v1:sphere", "8", "2", "fixed", "0.0078125", "4"]
    success(invoke(driver, [OPTION, "--targets", str(sphere["path"])], "segment", sphere_case, (1, advected)),
            "sphere rejection checkpoint")
    moved, noncanonical = altered_targets(sphere["path"], folder)
    unused = folder / "unused.bin"
    cases = dict(
        default_profile_rest=([], "evolve", ["periodic-blast-v1", "8", "2", "rigid-rest", "0.02", "16"],
                              "select fixed, rigid or separable"),
        projected_lab_rigid=([OPTION], "evolve", ["periodic-blast-v1", "8", "2", "rigid", "0.02", "16"],
                             "select fixed, rigid-rest, boost-b1 or boost-b2"),
        advection_without_targets=([OPTION], "initial", ["c03-field-advection-v1:sphere", "8", "2", "fixed"],
                                   "requires its own F02 target file"),
        mismatched_targets=([OPTION, "--targets", str(tube["path"])], "initial",
                            ["c03-field-advection-v1:sphere", "8", "2", "fixed"], "different field or mesh"),
        targets_on_blast=([OPTION, "--targets", str(sphere["path"])], "initial",
                          ["periodic-blast-v1", "8", "2", "fixed"], "different field or mesh"),
        default_resume_of_projected=([], "resume", [*base, 1, state, unused], "different C03 evolution case"),
        other_frame_resume=([OPTION], "resume", [base[0], "8", "2", "boost-b1", *base[4:], 1, state, unused],
                            "different C03 evolution case"),
        advection_on_default=([], "evolve", ["c03-field-advection-v1:sphere", "8", "2", "fixed", "1", "512"],
                              "expected periodic-blast-v1 or periodic-orszag-tang-v1"),
        other_targets_resume=([OPTION, "--targets", str(moved)], "resume", [*sphere_case, 1, advected, unused],
                              "different C03 evolution case"),
        noncanonical_target_word=([OPTION, "--targets", str(noncanonical)], "initial", sphere_case[:4],
                                  "16-digit binary64 words"),
    )
    outcomes = {}
    for label, (prefix, mode, args, message) in cases.items():
        result = invoke(driver, prefix, mode, args)
        require(result.returncode == 1 and message.encode() in result.stderr and not result.stdout
                and not unused.exists(), "failed closed for " + label)
        outcomes[label] = message
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("targets", type=Path, help="directory with sphere-8/targets.txt and tube_z-8/targets.txt")
    args = parser.parse_args()
    driver = args.driver.resolve(strict=True)
    program = pin(driver.read_bytes())
    targets = {}
    for fixture, field in ADVECTION.items():
        path = (args.targets / f"{field}-8" / "targets.txt").resolve(strict=True)
        targets[fixture] = dict(load_targets(path, fixture, 8), path=path)
    default_blast = success(subprocess.run([driver, "periodic-blast-v1", "8", "2"], capture_output=True, timeout=120),
                            "default blast export")
    records = []
    for fixture, end in FIXTURES:
        for motion in MOTIONS:
            with tempfile.TemporaryDirectory() as work:
                record = control(driver, program, fixture, end, motion, targets.get(fixture), Path(work))
                if fixture == "periodic-blast-v1" and motion == "fixed":
                    projected = (Path(work) / "initial.txt").read_bytes()
                    cells = [[line for line in body.splitlines() if line.startswith(b"CELL ")]
                             for body in (default_blast.stdout, projected)]
                    require(cells[0] == cells[1] and len(cells[0]) == 512,
                            "fixed blast projected cells equal the reviewed default export")
                    record["blast_cells_equal_default_export"] = True
            records.append(dict(fixture=fixture, motion=motion, **record))
    with tempfile.TemporaryDirectory() as work:
        rejected = rejections(driver, targets, Path(work))
    for value in targets.values():
        value.pop("midpoints")
        value["path"] = value["path"].name
    print(json.dumps(dict(schema="openmhd-c03-projected-controls-v1", driver=program, targets=targets,
                          records=records, rejected=rejected, passed=True),
                     sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
