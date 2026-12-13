"""Review the two-segment REANA restart controls against the direct outputs."""
import argparse
import json
from pathlib import Path
import tempfile

from prerequisites import case_outputs, unpacked, verify
from reduce import digest, read, read_physics, require, unpack
from segments import verify_list


def validate(root):
    checks = verify(root)
    require(checks["passed"], "verified wave and direct controls")
    build = checks["build"]
    records = {}
    for folder in sorted(root.glob("chain-*")):
        out, uid, run = case_outputs(folder, build, build["binary_sha256"], "run.json")
        key = run["fixture"], run["motion"]
        require(key not in records, "unique benchmark and frame")
        control, = [v for v in root.glob("preserve-*")
                    if tuple(read(v / "stage/control.json")[k] for k in ("fixture", "motion")) == key]
        ref = read(control / "state/outputs/control-result.json")
        direct = control / "state/outputs/direct.gz"
        require(run["flag"] == checks["flag"] and run["n"] == 8 and run["threads"] == 2
                and run["segment_steps"] == 2 and run["cap_count"] == 4 and run["end"] == ref["end"]
                and run["targets"] == ref["targets"] == "-"
                and unpacked(folder / "stage/driver.gz") == build["binary_sha256"]
                and len(run["commands"]) == len(run["segments"]) == 2, "short paired shock controls")
        require(all(c["code"] == 0 for c in run["commands"]), "completed trajectory")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            initial = unpack(out / "initial.gz", work / "initial.txt")
            trace = unpack(out / "trace.gz", work / "stitched.txt")
            require(initial == ref["initial_sha256"] == run["commands"][0]["stdout"]
                    and trace == unpacked(direct) == run["commands"][1]["stdout"], "direct output bytes")
            verify_list(run, run["segments"], work / "stitched.txt")
            review = read_physics(work, dict(run, profile="projected-initial-v1", audit=False), None)
            require(review["passed"] and review["stages"]["count"] == 8, "all restart stages")
        hashes = [digest(out / f"checkpoint-{i}.bin") for i in range(2)]
        require(hashes == [segment["checkpoint"] for segment in run["segments"]]
                and hashes[-1] == ref["checkpoint_sha256"], "direct final checkpoint bytes")
        records[key] = dict(workflow=uid, direct_workflow=checks["controls"][control.name]["workflow"],
                            initial=initial, trace=trace, checkpoints=hashes, stages=review["stages"])
    require(len(records) == len({v["workflow"] for v in records.values()}) == 4, "four restart pairs")
    return dict(build=build, flag=checks["flag"], passed=True,
                cases={f"{k[0]}-{k[1]}": v for k, v in records.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    print(json.dumps(validate(parser.parse_args().campaign), indent=2, allow_nan=False))
