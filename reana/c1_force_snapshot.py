"""Capture the original particle-mesh force words at one grid resolution and offset."""

import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def run(inputs):
    case = json.loads((inputs / "case.json").read_bytes())
    names = ("forces.json", "initial.json", "particles.csv.gz", "cosmology-box.gz")
    profile = case.get("force_profile")
    if profile is not None:
        names += ("candidate.json",)
    bodies = {name: (inputs / name).read_bytes() for name in names}
    if {name: pin(data) for name, data in bodies.items()} != case["files"]:
        raise ValueError("different same-snapshot force inputs")
    protocol = json.loads(bodies["forces.json"])
    selection = case["selection"]
    resources = protocol["pm_resources"]
    if (protocol["schema"] != "openmhd-c1-same-snapshot-forces-v1"
            or selection["side"] not in protocol["sides"]
            or selection["offset"] != protocol["shifts_in_cell_widths"][selection["phase"]]
            or selection["resources"] != resources):
        raise ValueError("different registered force grid or shift")
    switches = []
    if profile is not None:
        candidate = json.loads(bodies["candidate.json"])
        flag = {"gaussian-split-v1": "--gaussian-split", "gaussian-split-tsc-v1": "--gaussian-split-tsc"}.get(profile["name"])
        if (candidate["schema"] != "openmhd-c1-gaussian-split-validation-v1"
                or profile != candidate["force_profile"] or flag is None):
            raise ValueError("different registered Gaussian split")
        switches = [flag, str(profile["softening_comoving_mpc_over_h"])]

    initial = json.loads(bodies["initial.json"])["import"]
    particles = gzip.decompress(bodies["particles.csv.gz"])
    binary = gzip.decompress(bodies["cosmology-box.gz"])
    if pin(binary) != case["binary"] or pin(particles) != initial["output"] or pin(particles) != case["csv"]:
        raise ValueError("different executable or original particle words")
    workspace = Path("force-work")
    workspace.mkdir()
    (workspace / "initial.csv").write_bytes(particles)
    program = workspace / "cosmology-box"
    program.write_bytes(binary)
    program.chmod(0o755)

    header = initial["header"]
    argv = ["./cosmology-box", "--threads", str(resources["cpus"]), *switches, "--initial-forces", "initial.csv",
            str(header["box_length"]), str(selection["side"]),
            *(str(header[name]) for name in ("omega_m", "hubble_today", "gravitational_constant", "scale_factor")),
            *(str(value) for value in selection["offset"])]
    started = time.monotonic()
    try:
        child = subprocess.run(argv, cwd=workspace, capture_output=True, timeout=resources["seconds"])
    except subprocess.TimeoutExpired as error:
        stdout, stderr, returncode = error.stdout or b"", error.stderr or b"", None
    else:
        stdout, stderr, returncode = child.stdout, child.stderr, child.returncode
    elapsed = time.monotonic() - started
    packed = gzip.compress(stdout, compresslevel=5, mtime=0)
    rows = stdout.splitlines()
    complete = (returncode == 0 and len(rows) == case["particles"] + 1 and stdout.endswith(b"\n")
                and rows[0] == b"id,mass,x,y,z,gx,gy,gz")
    for name, data in (("forces.csv.gz", packed), ("native.stderr", stderr)):
        with Path(name).open("xb") as stream:
            stream.write(data)
    result = dict(schema="openmhd-c1-pm-force-snapshot-v1", case=case, argv=argv,
                  returncode=returncode, timed_out=returncode is None, seconds=elapsed, complete=complete,
                  raw=pin(stdout), output=pin(packed), stderr=pin(stderr))
    with Path("force-snapshot.json").open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
