"""One REANA workflow per registered first interval case."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import motion as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "d47ea2eb3f9c01c53b4c280c9d82f8b8b05d6036c69330738f37e66744022a43"
GROUPS = {"controls": "msf-c4ba968e8", "profiles": "msf-4ba968e8"}
METHODS = prior.METHODS
BASE = ("native", *METHODS)
SPLIT = tuple(k+"-split" for k in METHODS)
CONTROLS = ("frame", "oblique", "translate", "rebuild")


def commands(phase):
    require(phase in GROUPS, phase)
    if phase == "controls":
        for tag in CONTROLS:
            yield tag, f"{FLAGS} {prior.CONTROLS[tag]}"
    for mode in BASE if phase == "controls" else SPLIT:
        yield mode, f"env PROBE={mode} {FLAGS} --ignored {PREFIX}planar::interval"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + (".txt" if tag in CONTROLS else ".txt.xz"))


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def receipts(controls_only=False):
    records = {}
    for phase in (("controls",) if controls_only else GROUPS):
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
