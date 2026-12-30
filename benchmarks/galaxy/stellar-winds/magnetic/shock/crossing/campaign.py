"""One independent REANA workflow per tile, mesh and heat placement."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "core"))
from trial import (FLAGS, IMAGE_SHA, PREFIX, SIZES, WATCH, checked, prepare, require,
                   script, sha, CONTROLS as ORIGINAL)

BINARY = "c1f9d14be8e3a06ffa98f6fc43f1647600f251337828d22d4a7e52154658337e"
GROUPS = {"controls":"msj-c6f63bc90", "profiles":"msj-6f63bc90"}
SEEDS = (11, 104729, 130363, 155921)
MODES = ("flow", "quiet", "local", "quietlocal")
CONTROLS = {
    **{k: ORIGINAL[k] for k in ("jump","balance","energy","watch")},
    "observer": PREFIX + "stages::observing_preserves_the_evolution",
    "labels": PREFIX + "crossing::paired_seeds_keep_the_labels_and_the_observer_is_read_only",
    "payment": PREFIX + "crossing::direct_heat_keeps_every_payment_and_resets",
}


def cases():
    for n in reversed(SIZES):
        for seed in SEEDS:
            for mode in MODES if n == 192 else MODES[:2]:
                yield mode, n, seed


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for mode, n, seed in cases():
        env = f"env STARTUP={mode} CELLS={n} TILE={seed}"
        yield f"{mode}-{n}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}crossing::compare"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + (".txt.xz" if phase == "profiles" else ".txt"))


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def receipts():
    rows = {}
    for phase in GROUPS:
        rows[phase] = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
        failures = [tag for tag, body in rows[phase].items() if "\nSTOP " in body]
        print(phase, len(rows[phase]), "receipts verified, guard stops", failures)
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
