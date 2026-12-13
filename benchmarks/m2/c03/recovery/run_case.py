"""One REANA work item. Keep native solver output even on a physical failure."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import resource
import subprocess
import time


def materialize(source, dest, expected):
    data = gzip.decompress(Path(source).read_bytes())
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"{source} payload digest mismatch")
    dest.write_bytes(data)


def compress(path):
    digest = hashlib.sha256()
    with gzip.GzipFile(path.with_suffix(".gz"), "wb", compresslevel=3, mtime=0) as sink:
        with path.open("rb") as src:
            for chunk in iter(lambda: src.read(1024**2), b""):
                digest.update(chunk)
                sink.write(chunk)
    return digest.hexdigest()


def run():
    case = json.loads(Path("case.json").read_bytes())
    exe = Path("driver").absolute()
    materialize("driver.gz", exe, case["binary_sha256"])
    exe.chmod(0o755)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    materialize("runtime.gz", lib, case["libm"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent))
    mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
    if str(lib) not in mapping or "not found" in mapping:
        raise ValueError("unexpected runtime library resolution")
    targets = []
    if case["targets"] != "-":
        materialize("target.gz", Path("targets.txt"), case["targets"].split(":")[1])
        targets = ["--targets", "targets.txt"]
    for field in ("cpu.max", "memory.max", "cpuset.cpus.effective"):
        path = Path("/sys/fs/cgroup") / field
        if path.exists():
            case[field] = path.read_text().strip()
    common = [case["fixture"], str(case["n"]), str(case["threads"]), case["motion"]]
    clocks = [str(case["end"]), str(case["cap_count"])]
    if "prefix" in case:
        calls = [("trace", [case["flag"], *targets, "segment", *common, *clocks,
                            str(case["prefix"]), "cost-checkpoint.bin"])]
    else:
        calls = [("initial", [*targets, "initial", *common]),
                 ("trace", [case["flag"], *targets, "evolve", *common, *clocks])]
    case["commands"] = []
    for label, args in calls:
        path = Path(f"{label}.txt")
        args = ["--projected-initial-v1", *args]
        start = time.monotonic()
        if "segment_steps" in case and label == "trace":
            import segments
            case["segments"], code, stderr = segments.run(exe, env, case, path)
            args = None
        else:
            with path.open("wb") as stream:
                result = subprocess.run([exe, *args], stdout=stream, stderr=subprocess.PIPE, env=env)
            code, stderr = result.returncode, result.stderr.decode()
        elapsed = time.monotonic() - start
        case["commands"].append(dict(
            args=args, code=code, stdout=compress(path), stderr=stderr,
            seconds=elapsed, rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
        ))
        Path("run.json").write_text(json.dumps(case, indent=2) + "\n")
        if code:
            if label == "initial":
                Path("trace.gz").write_bytes(gzip.compress(b"", mtime=0))
            break


if __name__ == "__main__":
    run()
