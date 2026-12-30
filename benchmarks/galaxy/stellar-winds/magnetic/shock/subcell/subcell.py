"""One REANA workflow per registered joint reconstruction."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "pressure"))
import pressure as prior
from trial import FLAGS, IMAGE_SHA, PREFIX, WATCH, checked, prepare, require, script, sha

BINARY = "0efbfe77a8bf234bd52d00721f2cb6bb2095a13837c8fe372fc6de145a377f9c"
GROUPS = {"controls": "msj-c06a56995", "profiles": "msj-06a56995"}
SEEDS = prior.SEEDS
MODES = prior.MODES
CONTROLS = {
    **prior.CONTROLS,
    "observer": PREFIX + "planar::subcell_unchanged",
    "detect": "gas::planar::exchange::subcell::detect",
    "moments": "gas::planar::exchange::subcell::moments",
    "oblique": "gas::planar::exchange::subcell::geometry::oblique",
    "frame": "gas::planar::exchange::subcell::measure::shared_frame",
}


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for seed in SEEDS:
        for mode in MODES:
            env = f"env PLANAR=original STARTUP={mode} TILE={seed}"
            yield f"{mode}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::subcell"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + (".txt.xz" if phase == "profiles" else ".txt"))


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def receipts():
    records = {}
    for phase in GROUPS:
        records[phase] = {tag: packet(phase, tag, cmd) for tag,cmd in commands(phase)}
        failures = [tag for tag, body in records[phase].items() if "\nSTOP " in body]
        print(phase, len(records[phase]), "receipts verified, guard stops", failures)
    return records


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
