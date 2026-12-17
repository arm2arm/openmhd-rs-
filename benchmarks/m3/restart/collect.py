"""Collect a completed set of portable Slurm outputs after all allocations exit."""
import gzip
import json
from hashlib import sha256
from pathlib import Path
import io
import zipfile
import sys
import subprocess


def sha(b):
    return sha256(b).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def load(name):
    job = Path(name + ".id").read_text().strip()
    require(job.isdigit(), "Slurm ID")
    log = Path(name + "-" + job + ".log").read_text().splitlines()
    require(log[-1] == "COMPLETE " + job, "completion " + name)
    folder = Path(name)
    raw = gzip.decompress((folder / "records.gz").read_bytes())
    require(log[-2].endswith(" " + sha(raw)), "log digest " + name)
    row = json.loads(raw)
    require(row.get("job", job) == job, "matching job")
    if name == "serial8":
        row["job"] = job
    if row.get("rejection"):
        require(not (folder / "checkpoint").exists(), "no rejected output")
    else:
        raw = (folder / "checkpoint").read_bytes()
        require(sha(raw) == row["checkpoint"], "native file " + name)
        ref = dict(small4="serial4", p96="p8").get(name, "serial8")
        if name not in ("serial4", "small2", "p8"):
            require(raw == (Path(ref) / "checkpoint").read_bytes(), "byte comparison " + name)
    return row


def collect(intervals):
    for manifest in ("inputs", "binary", "case", "launch"):
        subprocess.run(["sha256sum", "--check", "--strict", "--quiet", manifest + ".sha256"], check=True)
    records = {name: load(name) for name in intervals if name not in ("test", "build")}
    files = ("allocation.py", "job.sh", "submit.sh", "case.py", "source.tar.gz", "registry.zip", "workspace.zip")
    inputs = {f: sha(Path(f).read_bytes()) for f in files}
    records = {"cases": records, "schedule": intervals, "inputs": inputs}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out:
        for name in ("serial4", "serial8", "p8", "small2"):
            out.writestr(zipfile.ZipInfo(name + ".bin"), (Path(name) / "checkpoint").read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        out.writestr(zipfile.ZipInfo("slurm.json"), json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(), compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(collect(json.loads(sys.argv[1])))
