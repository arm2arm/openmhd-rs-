"""One REANA work item comparing two binaries on the same worker in ABBA order."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

from run_case import materialize


def require(condition, label):
    if not condition:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def run():
    case = json.loads(Path("case.json").read_bytes())
    probe = json.loads(Path("reference.json").read_bytes())
    original, = probe["commands"]
    args = original["args"].copy()
    require(probe["source"] == case["source"] and probe["matrix"] == case["matrix"] and probe["n"] == 64
            and probe["threads"] == 8 and probe["prefix"] == 32 and original["code"] == 0
            and args[0:3] == ["--projected-initial-v1", case["flag"], "segment"]
            and args[3:7] == [probe["fixture"], "64", "8", probe["motion"]]
            and args[7:10] == [str(probe["end"]), str(probe["cap_count"]), "32"], "pinned comparison prefix")
    reference = gzip.decompress(Path("reference.gz").read_bytes())
    require(sha(reference) == original["stdout"] and reference.count(b"\nSTAGE ") == 64, "original trace")
    expected = b"".join(reference.splitlines(keepends=True)[:34])
    args[-2] = "16"
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    materialize("runtime.gz", lib, probe["libm"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent))
    binaries = {}
    for label, identity in case["builds"].items():
        exe = Path(label).absolute()
        materialize(label + ".gz", exe, identity["binary_sha256"])
        exe.chmod(0o755)
        mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
        require(str(lib) in mapping and "not found" not in mapping, "selected math runtime")
        binaries[label] = exe
    records, hashes = [], {}
    for i, label in enumerate(("before", "after", "after", "before")):
        path = Path(f"timing-{i}.csv")
        env["OPENMHD_C03_STEP_TIMINGS"] = str(path)
        args[-1] = f"step-{i}.bin"
        then = time.monotonic()
        result = subprocess.run([binaries[label], *args], env=env, capture_output=True, check=True)
        elapsed = time.monotonic() - then
        require(result.stdout == expected, "native prefix changed")
        digest = sha(Path(args[-1]).read_bytes())
        require(result.stderr.split()[-2].decode() == digest == hashes.setdefault(label, digest),
                "restart must repeat within each executable")
        with path.open() as stream:
            rows = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(stream)]
        require([row["step"] for row in rows] == list(range(1, 17)), "steps recorded")
        records.append(dict(version=label, seconds=elapsed, stdout=sha(result.stdout), args=args.copy(),
                            checkpoint=digest, timings=rows))
    Path("comparison.json").write_text(json.dumps(dict(case=case, records=records,
        native_match=True, checkpoint_match_within_each_build=True), indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    run()
