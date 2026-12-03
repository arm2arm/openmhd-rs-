"""Run one pinned native M2c case, retaining its raw output even on a step failure."""
import gzip
import hashlib
import json
import subprocess
import time
from pathlib import Path


def digest(body):
    return hashlib.sha256(body).hexdigest()


def split_file(path, prefix):
    parts = {}
    with path.open("rb") as stream:
        while True:
            block = stream.read(700_000)
            if not block:
                return parts
            name = f"{prefix}.part{len(parts):04d}"
            Path(name).write_bytes(block)
            parts[name] = {"sha256": digest(block), "bytes": len(block)}


def capture(case, args, wait_seconds):
    exe = Path("program")
    binary = gzip.decompress(Path("program.gz").read_bytes())
    if digest(binary) != case["binary"]:
        raise ValueError("native executable checksum mismatch")
    exe.write_bytes(binary)
    exe.chmod(0o755)
    command = [str(exe.resolve()), *args]
    start = time.monotonic()
    timed_out = False
    with Path("stdout.raw").open("xb") as out, Path("stderr.txt").open("xb") as err:
        try:
            rc = subprocess.run(command, stdout=out, stderr=err, timeout=wait_seconds).returncode
        except subprocess.TimeoutExpired:
            rc, timed_out = None, True
    seconds = time.monotonic() - start
    counts = {}
    raw_hash = hashlib.sha256()
    with Path("stdout.raw").open("rb") as data, Path("stdout.gz").open("xb") as dest:
        with gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0) as stream:
            for line in data:
                raw_hash.update(line)
                stream.write(line)
                words = line.split(None, 1)
                if words:
                    tag = words[0].decode("ascii", errors="replace")
                    counts[tag] = counts.get(tag, 0) + 1
    # Linux reports child peak RSS in KiB.
    import resource

    return dict(case=case, returncode=rc, timed_out=timed_out, seconds=seconds, counts=counts,
                parts=split_file(Path("stdout.gz"), "stdout"), stdout_sha256=raw_hash.hexdigest(),
                stderr_sha256=digest(Path("stderr.txt").read_bytes()),
                peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                native_stdout_bytes=Path("stdout.raw").stat().st_size)


def write_report(report):
    Path("result.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n")


def main():
    case = json.loads(Path("case.json").read_bytes())
    write_report(capture(case, case["args"], case["seconds"]))


if __name__ == "__main__":
    main()
