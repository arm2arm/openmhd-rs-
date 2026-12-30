"""One REANA workflow per live correction and quiet tile."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import interval as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "69aee854da950dc6e709b6fa9f07459c2ebf48aa3b2ab9863c21d590321e54ff"
GROUPS = {"profiles": "ms2-a907b942"}
SEEDS = prior.prior.SEEDS
METHODS = prior.METHODS


def commands(phase):
    require(phase == "profiles", phase)
    for method in METHODS:
        for seed in SEEDS:
            env = f"env PLANAR=original STARTUP=quiet TILE={seed} TRACKER=live-{method}"
            yield f"{method}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::two_spacings"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + ".txt.xz")


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def preflight():
    import assess
    old = assess.verify()
    require(len(old["screens"]) == 8 and all(q["passed"] for q in old["screens"]),
            "live interval prerequisite")
    print("Seven controls, two probes and eight interval comparisons verified")


def receipts():
    rows = {tag: packet("profiles", tag, cmd) for tag, cmd in commands("profiles")}
    print(len(rows), "two-spacing receipts verified")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", "preflight", *GROUPS])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        receipts()
    elif args.action == "preflight":
        preflight()
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
