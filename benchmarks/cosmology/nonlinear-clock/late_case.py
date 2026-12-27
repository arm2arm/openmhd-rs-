"""One REANA trajectory from the registered late snapshot. See LATE.md."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile

SOURCE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
END = 1.0048
# PM cap, interval count, short-force eta, quadrupole opening angle.
CASES = {
    "reference": (0.0003125, 16, None, None),
    "refined": (0.00015625, 31, None, None),
    "coarse": (0.0025, 2, None, None),
    "bucket": (0.0025, 2, 0.0025, None),
    "local": (0.0025, 2, 0.000625, None),
    "meshclock": (0.00125, 4, 0.0025, None),
    "opened": (0.0025, 2, 0.0025, 0.0),
    "tight": (0.0025, 2, 0.0025, 0.15),
    "quad": (0.0025, 2, 0.0025, 0.3),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def arguments(key):
    cap, _, eta, theta = CASES[key]
    args = ["./solver", "--threads", "8"]
    if theta is None:
        args += ["--gaussian-split-tsc", "0.01"]
    else:
        args += ["--treepm-quadrupole", "0.01", str(theta)]
    if eta is not None:
        args += ["--block-step", str(eta), "12"]
    return args + ["initial.csv", "100", "512", "0.308", "100", "43.0187083681447",
                   "1", str(cap), "epochs", "native"]


def run(key):
    if digest(Path("initial.csv")) != SOURCE:
        raise ValueError("wrong restart")
    Path("epochs").write_text(f"{END}\n")
    args = arguments(key)
    subprocess.run(args, check=True, timeout=3600)
    folder = Path("native")
    if digest(folder / "particles-0000.csv") != SOURCE:
        raise ValueError("solver changed the initial snapshot")
    files = ["configuration.txt", "snapshots.csv", "particles-0001.csv"]
    if CASES[key][2] is not None:
        files.append("block_timesteps.csv")
    packet = Path("endpoint.tar.gz")
    with tarfile.open(packet, "x:gz", compresslevel=2) as archive:
        for name in files:
            archive.add(folder / name, arcname=name)
    print(json.dumps(dict(case=key, command=args, initial=SOURCE, binary=digest(Path("solver")),
                          packet=digest(packet), files={k: digest(folder / k) for k in files}),
                     sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=CASES)
    run(parser.parse_args().key)
