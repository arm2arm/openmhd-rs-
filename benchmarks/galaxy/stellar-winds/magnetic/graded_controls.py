"""Verify the frozen REANA driver, test inventory and individual results."""

from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
REV = "d2157038509d822782006096274e9bf4ec874dcf"
BUILD = "8a343af75e96d42eeca7c01940444e44f4dc7b8c10954efb5a07b44ce282bb68"
DISC = "3a9fa231cd7cfeb0346480dd4edf05c9c33a58275bdf15935a86c65bbfc2d732"
ORIGINAL = "1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3"
PILOT = "oc3-gradepred215703-build.1"
CASES = {"mag": ("magnetic_start", 10), "wmag": ("wind_disc", 3),
         "gmag": ("galaxy_sim", 4), "graded": ("graded", 5)}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(blob):
    return sha256(blob).hexdigest()


def read(source, group, label):
    path = source / group / label
    job = (path / "intent").read_text().strip() + ".1"
    status, = json.loads((path / "status.last").read_bytes())
    require(job == "oc3-" + group + "-" + label + ".1"
            and status["name"] + "." + str(status["run_number"]) == job
            and status["status"] == "finished", job)
    return job, {key: (path / "out" / key).read_text() for key in ("progress", "receipt")}


def collect(source, target):
    records = dict([read(source, "gradepred215703", "build")])
    for prefix in CASES:
        group = prefix + REV[:7]
        for path in sorted((source / group).glob("*/intent")):
            job, artifact = read(source, group, path.parent.name)
            records[job] = artifact
    verify(records)
    target.parent.mkdir(exist_ok=True)
    with target.open("x") as f:
        json.dump(records, f, indent=2)
        f.write("\n")


def verify(records):
    first = records[PILOT]
    header = first["progress"].splitlines()
    require(header[:2] == [REV, BUILD] and header[-1] == "verified", PILOT)
    require(first["receipt"].splitlines()[-1] == "status 0", "preflight receipt")
    binary = {line.split()[1]: line.split()[0] for line in header[2:9]}
    require(binary["disc"] == DISC and binary["original"] == ORIGINAL and
            binary["runner"] == digest((HERE / "graded.sh").read_bytes()), "driver")
    listed = [line.removesuffix(": test") for line in header[9:-1]]
    require(len(listed) == len(set(listed)) == len(records)-1 == 22, "inventory")
    tested = []
    for prefix, (executable, count) in CASES.items():
        group = {n: r for n, r in records.items() if n.startswith("oc3-" + prefix + REV[:7] + "-")}
        require(len(group) == count, prefix)
        for job, artifact in group.items():
            receipt = artifact["receipt"].splitlines()
            progress = artifact["progress"].splitlines()
            require(binary[executable] + "  solver" in receipt and receipt[-1] == "status 0", job)
            selected, = [line[5:-7] for line in progress if line.startswith("test ") and line.endswith(" ... ok")]
            require(any(line.startswith("test result: ok. 1 passed; 0 failed;") for line in progress), job)
            tested.append(selected)
    require(sorted(tested) == sorted(listed), "missing or repeated test")


if __name__ == "__main__":
    target = HERE / "graded/controls.json"
    if len(sys.argv) == 2:
        collect(Path(sys.argv[1]), target)
    verify(json.loads(target.read_bytes()))
    print("The build preflight and all 22 individual controls passed.")
