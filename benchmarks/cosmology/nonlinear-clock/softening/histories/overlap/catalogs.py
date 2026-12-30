"""Bind C1 source receipts to REANA trajectory packets and lossless replay inputs."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import full
import adaptive_packets
from late_packets import unpack
from ledger import CLOCKS, N, BOX, require

digest = full.short.digest
STORE = adaptive_packets.STORE / "full"


def records():
    tags, jobs = full.release.launch()
    require(tuple(tags) == full.response.OUTER, "incomplete release")
    outer = full.short.inventory("full", jobs)
    runs = json.loads((HERE.parent/"full/provenance.json").read_bytes())["runs"]
    rows = {}
    for key, job in jobs.items():
        require(all(job[k] == runs[key][k] for k in ("name", "args", "threads", "cpu", "memory",
                                                     "inputs", "command_sha256", "image_sha256")),
                "launch changed "+key)
        rows[key] = (Path("full")/key, job["name"], outer[key])
    for key, (workflow, record) in adaptive_packets.receipts(False).items():
        rows[key] = (Path("middle")/key, workflow, record)
    require(len(rows) == 13, "incomplete inventory")
    return rows


def read(folder, record):
    path = folder/"particles-0003.csv"
    require(json.loads((folder/"receipt.json").read_bytes()) == record
            and digest(path) == record["files"][path.name], "changed endpoint "+record["case"])
    return full.short.old.read_particles(path, dict(particles=N, length_mpc_over_h=BOX), 1.)


def positions(state):
    # Explicit little-endian records, with no struct padding.
    packed = np.empty(N, dtype=[("id", "<u8"), ("xyz", "<f8", 3)])
    packed["id"] = state["id"]
    packed["xyz"] = np.column_stack([state[k] for k in "xyz"])
    return packed.tobytes()


def stage(root, target):
    rows = records()
    target.mkdir(parents=True, exist_ok=False)
    for clock in CLOCKS:
        path, _, row = rows["eps020-"+clock]
        state = read(root/path, row)
        (target/(clock+".bin")).write_bytes(positions(state))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--unpack", type=Path, metavar="PACKETS")
    action.add_argument("--stage", type=Path, metavar="POSITIONS")
    args = cli.parse_args()
    if args.stage:
        stage(args.root, args.stage)
    else:
        for folder, name, receipt in records().values():
            if args.list:
                print(folder, name)
            else:
                unpack(args.unpack/folder/"trajectory.tar.gz", args.root/folder, receipt)
