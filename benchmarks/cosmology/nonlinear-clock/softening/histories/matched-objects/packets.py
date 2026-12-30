"""List or unpack the original archived C1 trajectories for this comparison."""
import argparse
from pathlib import Path

from archive import RUST, full
from haloes import require
from late_packets import unpack


def inventory():
    _, jobs = full.release.launch()
    rows = full.short.inventory("full", jobs)
    result = {k: ("full", jobs[k]["name"], r) for k, r in rows.items()}
    for key, (workflow, record) in full.adaptive_packets.receipts(False).items():
        if key in RUST:
            result[key] = ("middle", workflow, record)
    require(set(result) == set(RUST), "incomplete workflow inventory")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--unpack", type=Path, nargs=2, metavar=("PACKETS", "NATIVE"))
    args = cli.parse_args()
    for key, (kind, workflow, record) in inventory().items():
        if args.unpack:
            source, out = args.unpack
            unpack(source/key/"trajectory.tar.gz", out/kind/key, record)
        else:
            print(key, workflow)
