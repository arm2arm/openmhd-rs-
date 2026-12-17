"""Collect verified native records after Slurm completes each allocation."""
import gzip
import io
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import zipfile


def sha(data):
    return sha256(data).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def case(name, job):
    require(int(Path(name + ".id").read_text()) == job, "case allocation")
    logs = Path(f"{name}-{job}.log").read_text().splitlines()
    require(logs[-1] == f"COMPLETE {job}", "Slurm exit")
    root = Path(name)
    raw = gzip.decompress((root/"records.gz").read_bytes())
    require(logs[-2] == f"CHECKED {name} " + sha(raw), "run digest")
    data = json.loads(raw)
    require(int(data["job"]) == job and data["name"] == name, "allocation identity")
    for i, rank in enumerate(data["ranks"]):
        for suffix, key in (("txt", "out"), ("log", "log")):
            require(sha((root/f"run-{i}.{suffix}").read_bytes()) == rank[key], "rank log")
    if name == "forged4":
        require(data.get("rejection") and not (root/"checkpoint").exists(), "rejection")
    else:
        saved = (root/"checkpoint").read_bytes()
        require(sha(saved) == data["checkpoint"], "native file")
        ref = {"p96":"p8", "p8":"p8", "small2":"small2"}.get(name, f"serial{data['side']}")
        require(saved == (Path(ref)/"checkpoint").read_bytes(), "reference image")
    return data


def collect(intervals):
    for manifest in ("binary", "launch"):
        subprocess.run(["sha256sum", "--check", "--strict", "--quiet", manifest+".sha256"], check=True)
    records = {k: case(k, v[0]) for k,v in intervals.items() if k not in ("build","test")}
    inputs = {p:sha(Path(p).read_bytes()) for p in ("rank.py","allocation.py","run.py","submit.sh","case.py","job.sh")}
    doc = dict(schedule=intervals, cases=records, inputs=inputs)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name in ("serial4","serial8","p8","small2"):
            if name in records:
                archive.writestr(zipfile.ZipInfo(name+".bin"), (Path(name)/"checkpoint").read_bytes(),
                                 compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr(zipfile.ZipInfo("slurm.json"),
                         json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
                         compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(collect(json.loads(sys.argv[1])))
