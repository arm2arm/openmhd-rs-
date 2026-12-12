"""Report resource probes for shock cases without counting them as endpoints."""
import argparse
import json
from pathlib import Path
import tempfile

from prerequisites import case_outputs, verify
from reduce import PROFILES, frozen_row, number, require, unpack
from stitch_segments import read_stage, receipt


def probes(root):
    controls = verify(root)
    require(controls["passed"], "verified wave and restart controls")
    build = controls["build"]
    records = {}
    for folder in sorted(root.glob("cost-*")):
        out, uid, run = case_outputs(folder, build, build["binary_sha256"], "run.json")
        key = run["matrix"]
        case = dict(run, profile="projected-initial-v1", audit=False)
        row = frozen_row(case)
        require(key == row["id"] and row["role"] == "accuracy" and key not in records
                and run["flag"] == controls["flag"] and run["prefix"] == 4, "four-step accuracy prefix")
        command, = run["commands"]
        expected = ["--projected-initial-v1", controls["flag"], "segment", run["fixture"], "64", "8",
                    run["motion"], str(run["end"]), str(run["cap_count"]), "4", "cost-checkpoint.bin"]
        require(command["code"] == 0 and command["args"] == expected, "native prefix command")
        marker = receipt(command["stderr"].encode())
        cap = run["end"] / run["cap_count"]
        with tempfile.TemporaryDirectory() as work:
            trace = Path(work) / "trace.txt"
            require(unpack(out / "trace.gz", trace) == command["stdout"], "prefix trace hash")
            with trace.open("rb") as stream:
                header = [PROFILES[controls["flag"]], *expected[3:7], str(run["cap_count"]), "-"]
                require(stream.readline() == (" ".join(header) + "\n").encode(), "prefix identity")
                model = stream.readline().split()
                require(model[0] == b"EVOLUTION" and list(map(number, model[1:3])) == [run["end"], cap],
                        "prefix endpoint and cap")
                clock = 0.
                for step in range(1, 5):
                    a = read_stage(stream.readline, case, step, b"predictor", clock, cap, None)
                    b = read_stage(stream.readline, case, step, b"corrector", clock, cap, None)
                    require(a == b and a[2] == cap, "paired prefix stages")
                    clock = a[1]
                require(not stream.read(1) and not marker["finished"] and marker["parent"] == "-"
                        and marker["first"] == 0 and marker["last"] == 4 and marker["time"] == clock,
                        "four steps and no endpoint")
        records[key] = dict(workflow=uid, trace=command["stdout"], seconds_including_startup=command["seconds"],
                            peak_rss_kib=command["rss_kib"], checkpoint=marker["digest"],
                            checkpoint_bytes=marker["size"], steps=4, end_time=clock)
    require(len(records) == len({row["workflow"] for row in records.values()}) == 4, "four distinct probes")
    return dict(build=build, flag=controls["flag"], endpoints=0, cases=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    print(json.dumps(probes(parser.parse_args().campaign), indent=2, allow_nan=False))
