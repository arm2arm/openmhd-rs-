"""One fixed-epoch, unshifted direct-split TSC force capture on REANA."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess


REVISION = "1d7e6b3b4644b535b36dd5622f53b03e8a318333"
BINARY = "58a99bfebb103e970ad027705fd43fb08f2125a7c108b4aa394e99b9d18335d9"
SOURCE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
SIZE = 60_198_332
CASES = {"eps005": "0.005", "eps010": "0.01", "eps020": "0.02"}


def sha(body):
    return hashlib.sha256(body).hexdigest()


def arguments(key):
    return ["./solver", "--threads", "8", "--gaussian-split-tsc", CASES[key],
            "--initial-forces", "initial.csv", "100", "512", "0.308", "100",
            "43.0187083681447", "1", "0", "0", "0"]


def run(key):
    initial = Path("initial.csv")
    if initial.stat().st_size != SIZE or sha(initial.read_bytes()) != SOURCE:
        raise ValueError("wrong late snapshot")
    if sha(Path("solver").read_bytes()) != BINARY:
        raise ValueError("wrong cosmology-box executable")
    args = arguments(key)
    raw = subprocess.run(args, stdout=subprocess.PIPE, check=True, timeout=900).stdout
    if (not raw.startswith(b"id,mass,x,y,z,gx,gy,gz\n")
            or raw.count(b"\n") != 1 + 64**3 or not raw.endswith(b"\n")):
        raise ValueError("incomplete native force CSV")
    packet = gzip.compress(raw, compresslevel=2, mtime=0)
    with Path("forces.csv.gz").open("xb") as stream:
        stream.write(packet)
    print(json.dumps(dict(case=key, revision=REVISION, command=args, initial=SOURCE,
                          binary=BINARY, raw=sha(raw), packet=sha(packet)), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    run(parser.parse_args().case)
