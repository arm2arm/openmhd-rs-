"""Independent REANA workflows for planar averages and aligned pressure."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent/"entropy"))
import matrix as prior
from trial import FLAGS, IMAGE_SHA, PREFIX, WATCH, checked, prepare, require, script, sha

BINARY = "42c86cc331d97127224bcbaf3e52f1435dac84fa3a5f1a4df1cf18d0bee6735b"
GROUPS = {"controls":"msp-c92dadd88", "profiles":"msp-92dadd88"}
SEEDS = prior.SEEDS
MODES = prior.MODES
CASES = ("original", "average", "mirror", "impulse")
N = prior.N
CONTROLS = {
    "jump": prior.CONTROLS["hydro"],
    "geometry": "voronoi::planar::polygon_and_moving_slab",
    "observer": PREFIX+"planar::unchanged",
    "average": PREFIX+"planar::conservative_input",
    "mirror": PREFIX+"planar::aligned_input",
    "pressure": PREFIX+"planar::first_shared_pressure",
}


def cases():
    for seed in SEEDS:
        for mode in MODES:
            for variant in CASES:
                yield variant,mode,seed


def commands(phase):
    if phase == "controls":
        for tag,test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for variant,mode,seed in cases():
        env = f"env PLANAR={variant} STARTUP={mode} TILE={seed}"
        yield f"{variant}-{mode}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::compare"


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
