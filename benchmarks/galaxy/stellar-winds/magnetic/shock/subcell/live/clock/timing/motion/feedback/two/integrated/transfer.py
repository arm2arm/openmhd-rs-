"""One REANA workflow per matched moving-face integral observer."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import spacing as prior
from trial import FLAGS, PREFIX, checked, prepare, require

BINARY = "ab729173cfae4b3d79687312c61e60a4c0ebf288d75905480d9e391b1d7741a8"
GROUPS = {"controls": "msi-c50967b0f", "profiles": "msi-50967b0f"}
SEEDS = prior.SEEDS
MODES = ("native", *prior.METHODS, *(m+"-split" for m in prior.METHODS))


def commands(phase):
    require(phase in GROUPS, phase)
    if phase == "controls":
        yield "patch", f"{FLAGS} gas::planar::integrals::reference::patch_velocity"
        yield "slab", f"{FLAGS} voronoi::planar::polygon_and_moving_slab"
        for mode in MODES:
            yield mode, f"env PROBE={mode} {FLAGS} --ignored {PREFIX}planar::integral_identity"
        return
    for mode in MODES:
        for seed in SEEDS:
            env = f"env PLANAR=original STARTUP=quiet TILE={seed} PROBE={mode}"
            yield f"{mode}-{seed}", f"{env} {FLAGS} --ignored {PREFIX}planar::integrated"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag + ".txt.xz")


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def receipts(phase):
    rows = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
    require(not any("\nSTOP " in row for row in rows.values()), "guard stop")
    print(len(rows), phase, "receipts verified")
    return rows


def preflight():
    import compare
    previous = compare.verify()
    require(len(previous["screens"]) == 12 and all(q["passed"] for q in previous["screens"]),
            "previous two-spacing decision")
    print("All 12 earlier two-spacing screens passed")
    return previous


def controls():
    packets = receipts("controls")
    for mode in MODES:
        rows = packets[mode].splitlines()
        plain, traced = (next(s for s in rows if s.startswith(k+" ")).split()[1:]
                         for k in ("PLAIN", "TRACED"))
        require(plain == traced and len(plain) == 4, "restart identity "+mode)
        count = sum(s.startswith("CELLINT ") for s in rows)
        require(count > 0 and sum(s.startswith("FACEINT ") for s in rows) == 6*count
                and sum(s.startswith("STEP ") for s in rows) == 2*count, "control coverage "+mode)
    print("Both patch controls and five unchanged restarts verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", "preflight", *GROUPS])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        controls()
        receipts("profiles")
    elif args.action == "preflight":
        preflight()
        controls()
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
