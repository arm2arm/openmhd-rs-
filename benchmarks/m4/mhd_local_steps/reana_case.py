"""Execute a single immutable local MHD validation case."""

import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import time


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(binary, command, base, label, threads):
    argv = [str(binary), *(str(threads) if value == "{threads}" else value for value in command)]
    start = time.monotonic()
    trace = base / (label + ".stdout")
    stderr = base / (label + ".stderr")
    with trace.open("wb") as out, stderr.open("wb") as err:
        status = subprocess.run(argv, stdout=out, stderr=err, cwd=base,
                                env=dict(os.environ, RAYON_NUM_THREADS=str(threads))).returncode
    return dict(argv=argv[1:], seconds=time.monotonic() - start, status=status,
                stdout=sha(trace), stderr=sha(stderr))


def restart(binary, case, raw):
    command = list(case["argv"])
    resume = list(case["resume"])
    records = {}
    if "probe_caps" in case:
        for cap in case["probe_caps"]:
            label = f"probe-{cap}"
            command[-1] = str(cap)
            records[label] = run(binary, [*command, "16", label + ".chk"], raw, label, 1)
            with (raw / (label + ".stdout")).open("rb") as stream:
                pending = any(int(row.split()[16]) > 0 for row in stream if row.startswith(b"LOCAL_EVENT "))
            if pending and records[label]["status"] == 0:
                resume[-1] = str(cap)
                break
        else:
            return dict(runs=records, cut=None, passed=False)
    maximum = "10000000"
    records["full"] = run(binary, [*command, maximum, "full.chk"], raw, "full", 1)
    with (raw / "full.stdout").open("rb") as stream:
        cut = next((int(row.split()[1]) for row in stream
                    if row.startswith(b"LOCAL_EVENT ") and int(row.split()[16]) > 0), None)
    if cut is None or records["full"]["status"] != 0:
        return dict(runs=records, cut=cut, passed=False)
    records["first"] = run(binary, [*command, str(cut), "partial.chk"], raw, "first", 1)
    identity = {}
    for threads in (1, 4):
        label = f"resume-{threads}"
        records[label] = run(binary, [*resume, maximum, "partial.chk", label + ".chk"],
                             raw, label, threads)
        if records["first"]["status"] == records[label]["status"] == 0:
            joined = (raw / "first.stdout").read_bytes() + (raw / (label + ".stdout")).read_bytes()
            identity[label] = dict(
                trace=hashlib.sha256(joined).hexdigest() == records["full"]["stdout"],
                checkpoint=sha(raw / (label + ".chk")) == sha(raw / "full.chk"),
            )
    return dict(runs=records, cut=cut, identity=identity, selected_cap_count=int(command[-1]),
                passed=len(identity) == 2 and all(all(i.values()) for i in identity.values()))


def main():
    case = json.loads(Path("case.json").read_bytes())
    binary = Path("native").resolve()
    binary.write_bytes(gzip.decompress(Path("binary.gz").read_bytes()))
    if sha(binary) != case["binary"]["sha256"]:
        raise ValueError("case driver differs from the verified release")
    binary.chmod(0o700)
    output = Path("outputs")
    output.mkdir()
    raw = Path("traces")
    raw.mkdir()
    if Path("catalog.txt").is_file():
        catalog = Path("catalog.txt")
        if sha(catalog) != case["catalog_sha256"]:
            raise ValueError("motion catalog digest differs from the case plan")
        (raw / "catalog.txt").write_bytes(catalog.read_bytes())
    threads = case["threads"]
    if case["variant"] == "restart":
        result = restart(binary, case, raw)
    else:
        runs = {"evolution": run(binary, case["argv"], raw, "evolution", threads)}
        if "initial" in case:
            runs["initial"] = run(binary, case["initial"], raw, "initial", threads)
        result = dict(runs=runs, passed=all(value["status"] == 0 for value in runs.values()))
    (output / "case-results.json").write_text(json.dumps(dict(case=case, **result), indent=2) + "\n")
    with tarfile.open(output / "traces.tar.gz", "w:gz", compresslevel=3) as archive:
        for path in sorted(raw.iterdir()):
            if path.suffix in (".stdout", ".stderr"):
                archive.add(path, arcname=path.name)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
