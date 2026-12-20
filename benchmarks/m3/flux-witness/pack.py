"""Pack only native solver outputs, selected numeric records, and portable provenance."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def selected(path, prefixes):
    return b"".join(s for s in path.read_bytes().splitlines(keepends=True)
                    if s.startswith(prefixes))


def pack(root, old, solver, paired, destination):
    jobs = dict(s.split() for s in (root / "jobs").read_text().splitlines())
    jobs.update(("prior-" + name, job) for name, job in
                (s.split() for s in (paired / "jobs").read_text().splitlines()))
    records = {}
    manifest = dict(
        source=(solver / "revision").read_text().strip(),
        control=(old / "revision").read_text().strip(),
        executable=sha(solver / "moving-owners-mpi"),
        control_executable=sha(old / "moving-owners-mpi"),
        fault_executable=sha(solver / "moving-face-faults"),
        jobs=jobs, placements={},
    )
    for name in jobs:
        path = paired / name[6:] if name.startswith("prior-") else root / name
        fault = name == "fault4"
        if not fault:
            records[name + "/checkpoint"] = (path / "checkpoint").read_bytes()
            records[name + "/binary.sha"] = (path / "binary.sha").read_bytes()
        ranks = sorted(path.glob("run-*.txt"))
        hosts = []
        placements = []
        for rank in range(len(ranks)):
            if len(ranks) > 1:
                number, host, cpus = (path / f"rank-{rank}").read_text().split()
                if int(number) != rank:
                    raise ValueError("wrong rank assignment")
                if host not in hosts:
                    hosts.append(host)
                placements.append([hosts.index(host), cpus])
            key = f"run-{rank}"
            records[name + "/" + key + ".txt"] = selected(
                path / (key + ".txt"),
                (b"TICK ", b"RESUME ", b"LLOYDFAULTS ", b"STENCILFAULTS ", b"SLOPEFAULTS "),
            )
            if name.startswith(("restart", "prior-restart")):
                records[name + "/" + key + ".log"] = selected(
                    path / (key + ".log"),
                    (b"RESTART ", b"PARENT ", b"COST ", b"FLUXBLOCKS ", b"LLOYDFLUX "),
                )
        manifest["placements"][name] = placements
    records["manifest.json"] = json.dumps(manifest, sort_keys=True, indent=2).encode()
    with zipfile.ZipFile(destination, "x") as archive:
        for name, raw in sorted(records.items()):
            if not name.endswith("/checkpoint") and (b"/" in raw or b"@" in raw):
                raise ValueError("unexpected path or address in solver record")
            archive.writestr(zipfile.ZipInfo(name), raw, compress_type=zipfile.ZIP_DEFLATED)
    print(sha(destination), destination.stat().st_size)


if __name__ == "__main__":
    pack(*map(Path, sys.argv[1:]))
