"""Prepare and verify the separately registered site controls."""
import argparse
from pathlib import Path
from trial import (FLAGS, HERE, IMAGE_SHA, PREFIX, SIZES, WATCH, checked, commands as original,
                   prepare, require, script, sha)

BINARY = "c9b1ca0712deb1f2dd28c3b8427d963761a68572e857938136e4683630e0ec82"
GROUPS = {"controls": "msl-c84291a0e", "profiles": "msl-84291a0e"}
MODES = ("inner", "outer")


def commands(phase):
    if phase == "controls":
        yield from original(phase)
        yield "sites", f"{FLAGS} {PREFIX}core::the_two_site_groups_are_complementary"
        return
    require(phase == "profiles", phase)
    for mode in MODES:
        for n in SIZES:
            env = f"env STARTUP={mode} CELLS={n}"
            yield f"{mode}-{n}", f"{env} {FLAGS} --ignored {PREFIX}core::compare"


def path_for(phase, tag):
    suffix = ".txt.xz" if phase == "profiles" or tag == "replay" else ".txt"
    return HERE / "rows" / "location" / phase / (tag + suffix)


def packet(phase, tag, cmd):
    return checked(phase, tag, cmd, path_for(phase,tag), GROUPS[phase], BINARY)


def receipts():
    rows = {}
    for phase in GROUPS:
        rows[phase] = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
        failures = [tag for tag, body in rows[phase].items() if "\nSTOP " in body]
        print("location", phase, len(rows[phase]), "receipts verified, guard stops", failures)
    for n in SIZES:
        require(f"GROUPS {n} 512 {64*n-512}\n" in rows["controls"]["sites"], "site identity")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", *GROUPS])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        receipts()
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
