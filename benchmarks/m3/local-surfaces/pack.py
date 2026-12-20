"""Retain the paired owner checks and dense shear observations."""
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tarfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
records = import_module("accepted-rings.pack")
records.RECORDS += (b"OPCELLS ", b"OPENCELLS ", b"CLOSEGAS ", b"CLOSEFIELD ",
                    b"WRITERRATES ", b"CELLBLOCKS ", b"CELLFAULTS ", b"POLYGONS ",
                    b"TENSORS ", b"SURFACES ")


def collect(folder, label, files):
    build = records.collect(folder, label, files)
    test = folder.with_name(folder.name.removesuffix("-cases") +
                            ("-dense" if label == "control" else ""))
    lines = (test / "targeted.log").read_text().splitlines()
    if not any(s.endswith("registered_shear_retains_positive_tiny_fan_weights ... ok")
               for s in lines):
        raise ValueError("missing full shear test")
    [storage] = [s for s in lines if s.startswith("DENSE_FACES ")]
    [closure] = [s for s in lines if s.startswith("REGISTERED_SHEAR_LOCAL_FAN ")]
    build["dense"] = json.loads(storage.split(" ", 1)[1])
    build["closure"] = closure.split()[1:]
    return build


def whole(folder, source, job, label, build, files):
    run = folder / f"whole-{source}4"
    key = f"{label}/whole4"
    log = (folder / f"m3face-whole-{job}.log").read_text().splitlines()
    if f"COMPLETE {job}" not in log or (run / "binary.sha").read_text().strip() != build["binary"]:
        raise ValueError("unverified fully retained run")
    rank, _, cpu = (run / "rank-0").read_text().split()
    if rank != "0" or len(list(run.glob("rank-*"))) != 1:
        raise ValueError("expected one rank")
    build["jobs"]["whole4"] = dict(job=job, nodes=[[0, cpu]])
    files[key + "/checkpoint"] = (run / "checkpoint").read_bytes()
    rows = [s for ext in ("txt", "log") for s in (run / f"run-0.{ext}").read_bytes().splitlines()
            if s.startswith((b"TICK ", b"SURFACES ", b"POLYGONS ", b"TENSORS ", b"COST "))]
    files[key + "/0.txt"] = b"\n".join(rows) + b"\n"


def main(old, new, archive, widths, one_rank):
    files = {}
    manifest = {label: collect(path, label, files)
                for label, path in (("control", old), ("packed", new))}
    jobs = (one_rank / "jobs").read_text().splitlines()
    if len(jobs) != 2:
        raise ValueError("two single-rank jobs required")
    for label, path, job in zip(("control", "packed"), (old, new), jobs):
        whole(one_rank, path.name.removesuffix("-cases"), job, label, manifest[label], files)
    source, first, target, second, complete = widths.read_text().splitlines()
    if not complete.startswith("COMPLETE "):
        raise ValueError("missing layout receipt")
    for label, revision, line in (("control", source, first), ("packed", target, second)):
        if revision != manifest[label]["source"] or not line.startswith("WIDTHS "):
            raise ValueError("layout source mismatch")
        manifest[label]["widths"] = list(map(int, line.split()[1:]))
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
