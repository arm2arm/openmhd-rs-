"""One fixed-input REANA replay. Time only the solver process."""
import csv
import gzip
import json
from pathlib import Path
import resource
import subprocess
import time

from case import compare_native, read_trace, NATIVE, SMALL
from packet import compact, digest, require, restore


def validate(plan,data):
    for name,value in plan["sparse"].items():
        require(digest(data[name].encode()) == value, "original trace " + name)
    series = read_trace(data,plan)
    if "counts" not in plan:
        require(set(data) == set(SMALL), "ordinary inventory")
        return series
    require(set(data) == set(SMALL) | {"crossings.csv"}, "combined inventory")
    for name,h in plan["first"].items():
        first = "".join(r for r in data[name].splitlines(keepends=True) if r.startswith("1,"))
        require(first and digest(first.encode()) == h, "first interval " + name)
    cold,warm = list(csv.DictReader(data["crossings.csv"].splitlines()))
    require(cold["step"] == "1" and cold["compared"] == "false" and not cold["retained"]
            and cold["inward"] == cold["outward"] == "0" and warm["step"] == "2"
            and warm["compared"] == "true" and all(int(r["preparation_ns"]) >= 0
            for r in (cold,warm)), "crossing history")
    require([int(warm[f]) for f in ("inward","outward")] == plan["counts"], "crossing counts")
    actual = [list(map(int,s.split(":"))) for s in warm["retained"].split("|") if s]
    require(actual == plan["retained"], "union of delays")
    clock = csv.DictReader(data["block_timesteps.csv"].splitlines())
    require([int(r["particles"]) for r in clock if r["step"]=="2"] == plan["population"],
            "population by applied bin")
    require(data["configuration.txt"].endswith("crossing_delay=direct-bidirectional-v1\n"),
            "configuration")
    return series


def execute(plan):
    packed = Path("packed.bin").read_bytes()
    require(digest(packed) == plan["packed"], "transport input")
    raw = restore(packed,plan["start"])
    require(digest(raw) == plan["initial"], "native input")
    Path("initial.csv").write_bytes(raw)
    Path("epochs").write_text(str(plan["end"])+"\n")
    start = time.perf_counter()
    subprocess.run(plan["command"], timeout=900, check=True)
    wall = time.perf_counter()-start
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    folder = Path("native")
    files = {f:digest((folder/f).read_bytes()) for f in NATIVE}
    require(plan["originals"].items() <= files.items(), "original file hashes")
    data = {f:(folder/f).read_text() for f in SMALL}
    if (folder/"crossings.csv").exists():
        data["crossings.csv"] = (folder/"crossings.csv").read_text()
    validate(plan,data)
    error = compare_native(data,plan)
    end = compact((folder/"particles-0001.csv").read_bytes())
    require(digest(restore(end,plan["end"])) == files["particles-0001.csv"], "endpoint round trip")
    Path("end.bin").write_bytes(end)
    output = gzip.compress(json.dumps(data,sort_keys=True).encode(),compresslevel=6,mtime=0)
    Path("trace.json.gz").write_bytes(output)
    print(json.dumps(dict(key=plan["key"], binary=digest(Path("solver").read_bytes()),
                          files=files, trace=digest(output), momentum_error=error,
                          wall_seconds=wall, user_seconds=usage.ru_utime,
                          system_seconds=usage.ru_stime, peak_kib=usage.ru_maxrss,
                          end_packet=digest(end)),sort_keys=True))


if __name__ == "__main__":
    execute(json.loads(Path("plan.json").read_bytes()))
