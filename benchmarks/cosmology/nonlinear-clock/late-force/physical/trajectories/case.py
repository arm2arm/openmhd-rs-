"""One fixed-length trajectory for a single REANA job."""
from hashlib import sha256
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys


SOURCE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
SIDES = (128, 256, 512)
CLOCKS = {4: "0.000078125", 8: "0.0000390625"}
CASES = {f"m{side}-s{n}": (side, n) for side in SIDES for n in CLOCKS}
END = 1.00030
CONTROLS = {
    "tsc-trajectory": ["nominal_width_matches_the_default_stepper",
                       "fixed_width_on_every_kick_including_the_seam",
                       "invalid_control_is_rejected"],
    "cosmology-box": ["physical_split_requires_direct_initial_forces",
                      "physical_split_reproduces_legacy_and_conserves_momentum",
                      "snapshot_preserves_stored_canonical_momentum",
                      "initial_particle_csv_converts_peculiar_velocity"],
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def command(key):
    side, steps = CASES[key]
    return ["./solver", "--threads", "8", "initial.csv", "100", str(side), "0.308",
            "100", "43.0187083681447", "0.01", "1.171875", "1", CLOCKS[steps],
            "target.txt", "endpoint.csv"]


def check_clock(key, epochs):
    _, steps = CASES[key]
    cap = float(CLOCKS[steps])
    require(len(epochs) == steps + 1 and epochs[0] == 1 and epochs[-1] == END, key + " epoch")
    for start, end in zip(epochs, epochs[1:]):
        require(start < end and abs(math.log(end) - min(math.log(start) + cap,
                math.log(END))) < 1e-14, key + " step size")


def run(key):
    require(digest("initial.csv") == SOURCE, "wrong initial catalogue")
    Path("target.txt").write_text(f"{END}\n")
    args = command(key)
    output = subprocess.run(args, stdout=subprocess.PIPE, timeout=900, check=True)
    epochs = json.loads(output.stdout)
    check_clock(key, epochs)
    raw = Path("endpoint.csv").read_bytes()
    require(raw.startswith(b"id,mass,x,y,z,vx,vy,vz,qx,qy,qz\n")
            and raw.endswith(b"\n") and raw.count(b"\n") == 64**3 + 1, "bad particle output")
    packet = gzip.compress(raw, compresslevel=2, mtime=0)
    with Path("endpoint.csv.gz").open("xb") as stream:
        stream.write(packet)
    print(json.dumps(dict(case=key, command=args, initial=SOURCE, binary=digest("solver"),
                          epochs=epochs, raw=sha256(raw).hexdigest(),
                          packet=sha256(packet).hexdigest()), sort_keys=True))


if __name__ == "__main__":
    run(*sys.argv[1:])
