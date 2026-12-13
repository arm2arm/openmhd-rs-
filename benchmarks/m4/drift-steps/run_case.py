"""One fixed- or rigid-rest Drift case, with dependent restart checks."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time


def digest(b):
    return hashlib.sha256(b).hexdigest()


def unpack(name, dest, expected):
    data = gzip.decompress(Path(name).read_bytes())
    if digest(data) != expected:
        raise ValueError(f"{name} different from release")
    dest.write_bytes(data)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    job = json.loads(Path("case.json").read_bytes())
    exe = Path("driver").absolute()
    unpack("vortex.gz", exe, job["binary_sha256"])
    exe.chmod(0o700)
    lib = Path("math/libm.so.6").absolute()
    lib.parent.mkdir()
    unpack("runtime.gz", lib, job["math_sha256"])
    env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent), RAYON_NUM_THREADS=str(job["threads"]),
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
               OPENMHD_M4_TIMING="1")
    mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
    require(str(lib) in mapping and "not found" not in mapping, "runtime")
    drift = ["--projected-initial-v1", "--cartesian-drift-hlld-v1"]
    local = ["--mhd-local-steps-v1"]
    split = [*drift, *local, "--half-box-clocks-v1"]
    calls = []

    def run(method, action="evolve", tail=(), reject=False):
        argc = 1 if action == "resume" else job["threads"]
        args = [*method, action, job["fixture"], str(job["n"]), str(argc), job["motion"],
                str(job["end"]), str(job["count"]), *tail]
        start = time.monotonic()
        result = subprocess.run([exe, *args], env=env, capture_output=True, timeout=5200)
        calls.append(dict(args=args, seconds=time.monotonic()-start, status=result.returncode,
                          stdout=digest(result.stdout), stderr=result.stderr.decode()))
        if reject:
            require(result.returncode and b"checkpoint belongs to a different evolution" in result.stderr
                    and not Path(tail[-1]).exists(), "cross-method restart accepted")
        else:
            result.check_returncode()
        return result.stdout

    report = dict(case=job, commands=calls)
    try:
        mode = job["mode"]
        if mode == "restart":
            data = run(split, "segment", ("16", "direct"))
            prefix = run(split, "segment", ("2", "partial"))
            last = prefix.splitlines()[-1].split()
            require(last[:2] == [b"LOCAL_EVENT", b"2"] and int(last[16]) > 0, "missing pending flux")
            for wrong in ((*drift, *local), (drift[0], *local)):
                run(wrong, "resume", ("14", "partial", "wrong"), reject=True)
            suffix = run(split, "resume", ("14", "partial", "resumed"))
            require(data == prefix + suffix, "event trace differs after resume")
            require(Path("direct").read_bytes() == Path("resumed").read_bytes(), "checkpoint mismatch")
            report.update(checkpoint=digest(Path("direct").read_bytes()), pending=int(last[16]))
        else:
            method = {"global": drift, "ref": drift, "equal": drift+local, "mixed": split, "cfl": drift+local}[mode]
            data = run(method)
        packed = gzip.compress(data, compresslevel=4, mtime=0)
        Path("trace.gz").write_bytes(packed)
        report.update(trace=digest(data), compressed=digest(packed))
    finally:
        Path("run.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
