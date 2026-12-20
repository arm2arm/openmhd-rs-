"""Retain native moving checkpoints and numeric rank logs with portable job metadata."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

RECORDS = (b"TICK ", b"RESUME ", b"ADJACENCY ", b"OPENADJ ", b"FITSETUP ", b"OPENSETUP ",
           b"RESTART ", b"PARENT ", b"COST ", b"OPFACES ", b"OPENFACES ")


def collect(folder, label, files):
    build = folder.with_name(folder.name.removesuffix("-cases"))
    binary = hashlib.sha256((build / "moving-owners-mpi").read_bytes()).hexdigest()
    jobs = {}
    cases = (folder / "jobs").read_text().splitlines()
    if label == "packed":
        cases.append("fault4 " + (folder / "fault.job").read_text().strip())
    for pair in cases:
        name, job = pair.split()
        runs = folder / name
        log = (folder / f"m3rows-{name}-{job}.log").read_text().splitlines()
        if f"COMPLETE {job}" not in log or (runs / "binary.sha").read_text().strip() != binary:
            raise ValueError("incomplete trial or changed executable")
        key = f"{label}/{name}"
        if name != "fault4":
            files[key + "/checkpoint"] = (runs / "checkpoint").read_bytes()
        hosts, nodes = [], []
        for rank in range(len(list(runs.glob("run-*.txt")))):
            if not name.startswith("serial"):
                actual, host, cpu = (runs / f"rank-{rank}").read_text().split()
                if int(actual) != rank:
                    raise ValueError("rank mismatch")
                if host not in hosts:
                    hosts.append(host)
                nodes.append([hosts.index(host), cpu])
            records = []
            for suffix in ("txt", "log"):
                for line in (runs / f"run-{rank}.{suffix}").read_bytes().splitlines():
                    if (name == "fault4" and suffix == "txt") or line.startswith(RECORDS):
                        records.append(line)
            files[f"{key}/{rank}.txt"] = b"\n".join(records) + b"\n"
        jobs[name] = dict(job=job, nodes=nodes)
    fault = hashlib.sha256((build / "moving-face-faults").read_bytes()).hexdigest()
    return dict(binary=binary, fault=fault, source=(build / "revision").read_text().strip(), jobs=jobs)


def main(old, new, archive):
    files = {}
    manifest = {label: collect(path, label, files)
                for label, path in (("control", old), ("packed", new))}
    files["manifest.json"] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    with tarfile.open(archive, "x:xz") as out:
        for name, data in sorted(files.items()):
            if not name.endswith("/checkpoint") and (b"/" in data or b"@" in data):
                raise ValueError("unexpected path or address in rank log")
            header = tarfile.TarInfo(name)
            header.size = len(data)
            out.addfile(header, io.BytesIO(data))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
