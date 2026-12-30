"""Verify the paired increment-count supplement using the weight sweep as a control."""
import argparse
import io
import json
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from audit import FILES, frame_hashes, frozen, require, sha, solves, stages

CONTROLS = ("first_increment", "mesh_identity", "squared_remainder")
CASES = ("first-mesh", "both-mesh", "first-one", "both-one")


def receipts():
    archive = json.loads((HERE/"runs.json").read_bytes())
    runs = archive["runs"]
    require(set(runs) == set(CONTROLS+CASES) and len({r["workflow"] for r in runs.values()}) == 7,
            "workflow set")
    for key, r in runs.items():
        msg = r["progress"]
        lines = r["receipt"].splitlines()
        test = key
        if key in CASES:
            test = "first_pass" if key.startswith("first-") else "trajectory"
            require(f"PAIR_N=16 PAIR_STOP=short WEIGHT={key.split('-')[1]};" in r["args"][-1],
                    "weight selection")
        n = 1 if key in CONTROLS else 4
        require(r["threads"] == r["cpu"] == n and r["memory"] == ("3Gi" if n == 1 else "4Gi"),
                "resources")
        require(f"test moving3::frozen_tube::weights::{test} ... ok" in msg and
                "1 passed; 0 failed" in msg and f"{archive['solver_sha256']}  solver" in lines and
                lines[-2:] == ["status 0", f"{sha(msg.encode())}  progress"], "receipt")
    return runs


def summary(root, short):
    runs = receipts()
    result = {}
    for key in CASES:
        mode, weight = key.split("-")
        original = short["weights"][weight]
        files = {f: (root/key/f).read_bytes() for f in FILES}
        for name, blob in files.items():
            require(f"{sha(blob)}  {name}" in runs[key]["progress"].splitlines(), "artifact digest")
            if mode == "both":
                require(sha(blob) == original["files"][name], "two-pass repeat")
        data, buf, log = (lzma.decompress(files[name]) for name in FILES)
        n, times = frozen.schedule("short-16")
        seed, rows = frozen.frames(io.BytesIO(buf), n, times)
        identity = key == "both-mesh"
        check = stages(data, seed, rows, identity)
        ref = short["reference"]
        require(seed == ref["initial_b2"] and check["reference_sha256"] == ref["stages"] and
                frame_hashes(buf, n, times, identity) == ref["hashes"], "different reference")
        if mode == "first":
            require(log.startswith(b"TUBE_FIRST_1 "), "expected discarded second increment")
            # Only the tag differs. Verify the diagnostics of both computed solves.
            log = log.replace(b"TUBE_FIRST_1 ", b"TUBE_WEIGHT_1 ", 1)
        solver = solves(log, n, times[-1], weight)
        endpoint = rows[-1]["shadow"]
        result[key] = dict(solver=solver, checks=check, endpoint=endpoint,
                           files={k: sha(v) for k, v in files.items()})
    changes = {}
    for metric in ("energy", "axial", "translation"):
        change = {w: result["both-"+w]["endpoint"][metric]-result["first-"+w]["endpoint"][metric]
                  for w in ("mesh", "one")}
        changes[metric] = dict(**change, difference=change["one"]-change["mesh"])
    return dict(cases=result, change_from_second=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    sweep = json.loads((HERE.parent/"report.json").read_bytes())["groups"]["short-16"]
    print(json.dumps(summary(parser.parse_args().root, sweep), indent=2, allow_nan=False, sort_keys=True))
