"""One fixed-physical-split measurement on the pinned late catalogue."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess


SOURCE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
PHASES = {"origin": ["0", "0", "0"], "whole": ["1", "-2", "3"], "half": ["0.5"] * 3}
SIDES = (128, 256, 512)
CASES = {f"{side}-{key}": (side, delta) for side in SIDES for key, delta in PHASES.items()}


def command(key):
    side, displacement = CASES[key]
    return ["./solver", "--threads", "8", "--gaussian-split-tsc", "0.01",
            "--split-length", "1.171875", "--initial-forces", "initial.csv",
            "100", str(side), "0.308", "100", "43.0187083681447", "1", *displacement]


def run(key):
    if sha256(Path("initial.csv").read_bytes()).hexdigest() != SOURCE:
        raise ValueError("wrong late snapshot")
    binary = sha256(Path("solver").read_bytes()).hexdigest()
    args = command(key)
    raw = subprocess.run(args, stdout=subprocess.PIPE, timeout=900, check=True).stdout
    if (not raw.startswith(b"id,mass,x,y,z,gx,gy,gz\n")
            or raw.count(b"\n") != 1 + 64**3 or not raw.endswith(b"\n")):
        raise ValueError("incomplete force table")
    packet = gzip.compress(raw, compresslevel=2, mtime=0)
    with Path("forces.csv.gz").open("xb") as stream:
        stream.write(packet)
    print(json.dumps(dict(case=key, command=args, initial=SOURCE, binary=binary,
                          raw=sha256(raw).hexdigest(), packet=sha256(packet).hexdigest()),
                     sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    run(parser.parse_args().case)
