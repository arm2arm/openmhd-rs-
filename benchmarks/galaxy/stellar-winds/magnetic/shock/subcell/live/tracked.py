"""One REANA workflow per registered live shock evolution."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import subcell as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "c7906d63b2482ba864a13eaf7011c9ecb43a1354adf6f4005856a3f4a3b127f6"
GROUPS = {"controls": "mst-c21670867", "profiles": "mst-21670867"}
SEEDS = prior.SEEDS
MODES = prior.MODES
CONTROLS = {
    **prior.CONTROLS,
    "area": PREFIX + "planar::area_step",
    "margin": PREFIX + "planar::margin_step",
}
METHODS = ("area", "margin")


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for method in METHODS:
        for seed in SEEDS:
            for mode in MODES:
                env = f"env PLANAR=original STARTUP={mode} TILE={seed} TRACKER=live-{method}"
                yield f"{method}-{mode}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::tracked"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + (".txt.xz" if phase == "profiles" else ".txt"))


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def receipts():
    records = {}
    for phase in GROUPS:
        records[phase] = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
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
