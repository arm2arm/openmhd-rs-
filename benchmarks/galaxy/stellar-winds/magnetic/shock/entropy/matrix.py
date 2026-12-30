"""One REANA workflow per jump, replay or controlled collision."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent/"crossing"))
import campaign as prior
from trial import FLAGS, IMAGE_SHA, PREFIX, WATCH, checked, prepare, require, script, sha

BINARY = "24dc113fde084c27689083bcfe9da7897f4236c79d69b6014f1aa983df843d62"
GROUPS = {"controls":"mse-c97c77645", "profiles":"mse-97c77645"}
SEEDS = prior.SEEDS[1:]
MODES = ("flow", "quiet")
BRANCHES = ("field", "gas")
N = 96
CONTROLS = {
    **{k: prior.CONTROLS[k] for k in ("jump","balance","energy","watch")},
    "hydro": PREFIX+"entropy::hydro_shock_jump",
    "magnetic": PREFIX+"entropy::magnetic_replay",
    "gas": PREFIX+"entropy::gas_replay",
}


def cases():
    for seed in SEEDS:
        for mode in MODES:
            for branch in BRANCHES:
                yield branch, mode, seed


def commands(phase):
    if phase == "controls":
        for tag,test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for branch,mode,seed in cases():
        env = f"env COLLISION={branch} STARTUP={mode} TILE={seed}"
        yield f"{branch}-{mode}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}entropy::compare"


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
