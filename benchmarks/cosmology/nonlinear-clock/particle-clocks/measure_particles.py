"""Read the matched 512³ trajectories and measure individual particle response."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from particle_response import analyze, require

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
import adaptive_clocks as clocks
import adaptive_packets as packets
import adaptive_run as runner
from replay_gravity_time_bins import read_particles

TESTS = {"periodic", "rank", "linear_quantiles", "three", "interaction", "degenerate", "invalid"}
WINDOW = dict(particles=runner.SIZE, length_mpc_over_h=100.)


def controls():
    folder = HERE/"controls"
    meta = json.loads((folder/"provenance.json").read_bytes())
    inputs = {k: runner.digest(HERE/k) for k in ("test_response.py", "particle_response.py")}
    require(meta["revision"] == "a01e1ba0022cc835a9d2057ee69280f0ac1c9bf9"
            and set(meta["runs"]) == TESTS, "control inventory")
    for key, job in meta["runs"].items():
        raw = (folder/(key+".txt")).read_bytes()
        method = "Sensitivity.test_"+key
        require(job["inputs"] == inputs and job["args"] == ["python3", "-B", "test_response.py", method, "-v"]
                and job["name"] == "om26-idc27p-"+key.replace("_", "-")+".1" and job["group"] == "idc27p"
                and job["cpu"] == job["threads"] == 1 and job["memory"] == "1Gi"
                and job["return_code"] == 0 and job["trailing_lfs_removed"] in (0, 1)
                and runner.sha256(raw).hexdigest() == job["archived_sha256"]
                and runner.sha256(raw+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"]
                and raw.splitlines()[0] == f"test_{key} (__main__.{method}) ... ok".encode()
                and b"\nRan 1 test in " in raw and raw.rstrip().endswith(b"\nOK"), method)
    return runner.digest(folder/"provenance.json")


def verify(root, key):
    compact = clocks.review(key)["cases"][key]
    path = packets.STORE/"clocks"/key/"progress.json"
    row = json.loads(path.read_bytes())
    require(runner.digest(path) == compact["output_sha256"] and runner.CASES[key][0] == 512,
            "changed progress or mesh")
    packets.replay(root/key, key, False, row)
    return dict(workflow=compact["workflow"], output=compact["output_sha256"],
                snapshots=[row["files"][f"particles-{i:04}.csv"] for i in range(4)])


def epoch(root, records, index, a):
    fields = {}
    for key, evidence in records.items():
        path = root/key/f"particles-{index:04}.csv"
        require(runner.digest(path) == evidence["snapshots"][index], "changed endpoint")
        fields[key] = read_particles(path, WINDOW, a)
    for data in fields.values():
        require(all(np.array_equal(fields["coarse"][k], data[k]) for k in ("id", "mass")), "ID or mass")
    ids = fields["coarse"]["id"].tolist()
    result = dict(scale_factor=a)
    for name, prefix in (("position", ""), ("velocity", "v")):
        vectors = {key: np.column_stack([data[prefix+axis] for axis in "xyz"]).tolist()
                   for key, data in fields.items()}
        result[name] = analyze(ids, vectors, name == "position")
        del vectors
    return result


def measure(root, joint):
    pin = controls()
    cases = ["coarse", "fine", "local"] + (["joint"] if joint else [])
    records = {key: verify(root, key) for key in cases}
    rows = [epoch(root, records, i, a) for i, a in enumerate(runner.EPOCHS, 1)]
    return dict(schema="openmhd-c1-particle-clock-response-v1", controls=pin,
                launch=clocks.LAUNCH, particles=runner.SIZE, histories=records, epochs=rows,
                coverage="four 512 PM clocks" if joint else "three 512 PM clocks, joint excluded")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path, help="directory containing the verified native case folders")
    cli.add_argument("--joint", action="store_true", help="include the fourth PM512 history")
    print(json.dumps(measure(**vars(cli.parse_args())), allow_nan=False, sort_keys=True, indent=2))
