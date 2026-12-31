"""One REANA workflow per registered matched gas step case."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import tracked as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "8add4053941f41a018abb1d417ba081c59c58dd607a82372120afddd7ba246a2"
GROUPS = {"controls": "msk-cb395dbf0", "profiles": "msk-b395dbf0"}
SEEDS = prior.SEEDS
FACTORS = (1, 2, 4)
CONTROLS = {
    **prior.CONTROLS,
    "base": PREFIX + "planar::base_clock",
    "half": PREFIX + "planar::half_clock",
    "quarter": PREFIX + "planar::quarter_clock",
}
METHODS = ("native", *prior.METHODS)


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for factor in FACTORS:
        for method in METHODS:
            tracker = method if method == "native" else "live-" + method
            for seed in SEEDS:
                env = f"env PLANAR=original STARTUP=quiet TILE={seed} TRACKER={tracker} FACTOR={factor}"
                tag = f"r{factor}-{method}-{seed}"
                yield tag, f"{env} {FLAGS} --ignored {PREFIX}planar::refined"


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
