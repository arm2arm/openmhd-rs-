"""One shared-step trajectory for the late matched softening measurement."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
if (HERE.parent / "softening_case.py").is_file():
    sys.path.insert(0, str(HERE.parent))
from softening_case import BINARY, CASES as EPS, REVISION, SIZE, SOURCE, sha

END = 1.0048
CLOCKS = {62: "0.000078125", 123: "0.0000390625"}
CASES = {f"{k}-s{count}": (eps, cap, count) for k, eps in EPS.items() for count, cap in CLOCKS.items()}
FILES = ("configuration.txt", "snapshots.csv", "particles-0001.csv")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def arguments(key):
    eps, cap, _ = CASES[key]
    return ["./solver", "--threads", "8", "--gaussian-split-tsc", eps,
            "initial.csv", "100", "512", "0.308", "100", "43.0187083681447",
            "1", cap, "epochs", "native"]


def verify(key, config, snapshots):
    eps, cap, count = CASES[key]
    items = [line.split("=", 1) for line in config.splitlines()]
    require(len(items) == 9 and all(len(item) == 2 for item in items), "configuration fields")
    model = dict(items)
    require(model.pop("model", None) == "flat-lambda-cdm-gaussian-split-tsc-v1", "force law")
    expected = dict(softening_comoving=float(eps), max_log_step=float(cap), mesh_side=512,
                    box_length=100, particles=64**3, omega_m=0.308, hubble_today=100, g=43.0187083681447)
    require({k: float(v) for k, v in model.items()} == expected, "configuration")
    rows = list(csv.reader(snapshots.splitlines()))
    require(len(rows) == 3 and rows[0] == ["snapshot", "scale_factor", "redshift", "step"], "epochs")
    for row, i, a, steps in zip(rows[1:], (0, 1), (1., END), (0, count)):
        require(len(row) == 4 and int(row[0]) == i and float(row[1]) == a and int(row[3]) == steps
                and abs(float(row[2])-(1/a-1)) < 1e-14, "output scale or step")


def run(key):
    initial, folder = Path("initial.csv"), Path("native")
    require(initial.stat().st_size == SIZE and sha(initial.read_bytes()) == SOURCE, "wrong input")
    require(sha(Path("solver").read_bytes()) == BINARY, "wrong executable")
    Path("epochs").write_text(f"{END}\n")
    args = arguments(key)
    subprocess.run(args, check=True, timeout=3600)
    require(sha((folder / "particles-0000.csv").read_bytes()) == SOURCE, "initial state")
    verify(key, (folder / FILES[0]).read_text(), (folder / FILES[1]).read_text())
    packet = Path("endpoint.tar.gz")
    with tarfile.open(packet, "x:gz", compresslevel=2) as archive:
        for name in FILES:
            archive.add(folder / name, arcname=name)
    print(json.dumps(dict(case=key, revision=REVISION, command=args, initial=SOURCE, binary=BINARY,
                          packet=sha(packet.read_bytes()), files={k: sha((folder/k).read_bytes())
                                                               for k in FILES}), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=CASES)
    run(parser.parse_args().key)
