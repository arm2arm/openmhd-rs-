"""REANA worker for a short timing comparison. The reference is a prior 8-thread prefix."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from run_case import materialize


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def run():
    case = json.loads(Path("case.json").read_bytes())
    original = json.loads(Path("reference.json").read_bytes())
    command, = original["commands"]
    args = command["args"].copy()
    require(args[:7] == ["--projected-initial-v1", case["flag"], "segment", "periodic-orszag-tang-v1",
                         "64", "8", "rigid-rest"] and args[7:10] == ["1.0", "6144", "32"]
            and command["code"] == 0 and case["reference"] == original["source"]
            and original["libm"] == case["libm"], "registered 32-step prefix")
    reference = gzip.decompress(Path("reference.gz").read_bytes())
    require(sha(reference) == command["stdout"], "reference trace hash")
    header, rest = reference.split(b"\n", 1)
    words = header.split()
    require(words[3] == b"8" and rest.count(b"\nSTAGE ") == 64, "complete reference")
    args[5] = str(case["threads"])
    words[3] = args[5].encode()
    expected = b" ".join(words) + b"\n" + rest
    exe = Path("driver").absolute()
    materialize("driver.gz", exe, case["binary_sha256"])
    exe.chmod(0o755)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    materialize("runtime.gz", lib, case["libm"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent))
    env.pop("OPENMHD_C03_STEP_TIMINGS", None)
    mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
    require(str(lib) in mapping and "not found" not in mapping, "selected runtime")
    records = []
    for mode in ("plain", "timed"):
        if mode == "timed":
            env["OPENMHD_C03_STEP_TIMINGS"] = "phases.csv"
        args[-1] = mode + ".bin"
        then = time.monotonic()
        result = subprocess.run([exe, *args], env=env, capture_output=True, check=True)
        elapsed = time.monotonic() - then
        checkpoint = sha(Path(args[-1]).read_bytes())
        require(result.stdout == expected and result.stderr.split()[-2].decode() == checkpoint,
                "same scientific trace and valid checkpoint")
        records.append(dict(args=args.copy(), seconds=elapsed, stdout=sha(result.stdout),
                            receipt=result.stderr.decode(), checkpoint=checkpoint))
    require(records[0]["receipt"] == records[1]["receipt"], "enabling timing changed restart bytes")
    with Path("phases.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    require([int(r["step"]) for r in rows] == list(range(1, 33)), "one record per step")
    report = dict(case=case, reference_trace=command["stdout"], records=records,
                  timings_sha256=sha(Path("phases.csv").read_bytes()), reference_match_except_team_size=True,
                  checkpoint_match_within_build=True)
    Path("timing.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    run()
