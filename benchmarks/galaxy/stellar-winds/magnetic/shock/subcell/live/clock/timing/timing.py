"""One REANA workflow per registered read-only crossing-time case."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import ladder as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "05d2af62a6b84298f3ee8c67860df88bbd183e54458111c9cd8d08b4434fa770"
GROUPS = {"controls": "msu-c9fb9918c", "profiles": "msu-9fb9918c"}
SEEDS = prior.SEEDS
CONTROLS = {
    **prior.CONTROLS,
    "flat": "gas::planar::exchange::subcell::timing::aligned",
    "diagonal": "gas::planar::exchange::subcell::timing::oblique",
    "area-audit": PREFIX + "planar::area_timing",
    "margin-audit": PREFIX + "planar::margin_timing",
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
            env = f"env PLANAR=original STARTUP=quiet TILE={seed} TRACKER=live-{method}"
            yield f"{method}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::timed"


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
