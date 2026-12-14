"""Run one registered case, with dependent restart comparisons when requested."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

SOURCE = "20645f84418610c84dcf78b24a42320386aba34c"
FRAMES = ("fixed", "rigid-rest")
GLOBAL = ["--projected-initial-v1", "--cartesian-drift-hlld-v1"]
LOCAL = GLOBAL + ["--mhd-local-steps-v1"]
SHARED = LOCAL + ["--shared-stages-v1"]
SPLIT = ["--half-box-clocks-v1"]
WIDE = LOCAL + ["--wide-shared-stages-v1"]
METHODS = {"global": GLOBAL, "equal": SHARED, "restart": SHARED + SPLIT,
           "split": SHARED + SPLIT, "mid": LOCAL, "auto": SHARED, "wide": WIDE}
CASES = {
    "short": [("global", 4), ("equal", 4), ("restart", 4)],
    "order": [("global", 32), ("equal", 32), *(("split", n) for n in (32, 64, 128))],
    "cost": [("mid", 16), ("auto", 16), ("wide", 16),
             *(("global", n) for n in (96, 104, 112, 120, 128, 256, 512))],
}


def jobs(phase):
    n = 8 if phase == "short" else 16
    end = {"short": 1/512, "order": 1/64, "cost": 1/8}[phase]
    return {f"{phase}-{frame}-{mode}-{count}":
            dict(frame=frame, mode=mode, n=n, count=count, end=end)
            for mode, count in CASES[phase] for frame in FRAMES}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def run():
    config = json.loads(Path("case.json").read_bytes())
    require(config["source"] == SOURCE and config["runner"] == sha(Path(__file__).read_bytes()),
            "source or runner")
    job = jobs(config["phase"])[config["key"]]
    if Path("driver.gz").exists():
        data = gzip.decompress(Path("driver.gz").read_bytes())
        require(sha(data) == config["binary"], "archive")
        with Path("driver").open("xb") as f:
            f.write(data)
        Path("driver").chmod(0o700)
    require(sha(Path("driver").read_bytes()) == config["binary"], "driver")
    env = dict(os.environ, RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENMHD_M4_TIMING="1")
    calls = []
    record = dict(case=config, parameters=job, calls=calls)

    def invoke(method, action="evolve", tail=(), reject=False):
        threads = "1" if action == "resume" else "4"
        cmd = [*method, action, "periodic-orszag-tang-v1", str(job["n"]), threads,
               job["frame"], str(job["end"]), str(job["count"]), *tail]
        start = time.monotonic()
        p = subprocess.run(["./driver", *cmd], env=env, capture_output=True, timeout=1800)
        call = dict(args=cmd, status=p.returncode, elapsed=time.monotonic()-start,
                    stdout=sha(p.stdout), stderr=sha(p.stderr))
        calls.append(call)
        if reject:
            require(p.returncode and b"checkpoint belongs to a different evolution" in p.stderr
                    and not Path(tail[-1]).exists(), "cross-method restart")
            return
        if p.returncode:
            Path("failure.log").write_bytes(p.stderr)
            p.check_returncode()
        tag, seconds = p.stderr.splitlines()[0].split()
        require(tag == b"M4_TIMING" and 0 < float(seconds) <= call["elapsed"], "driver timing")
        call["solver"] = float(seconds)
        if tail:
            call["checkpoint"] = sha(Path(tail[-1]).read_bytes())
        return p.stdout

    try:
        method = METHODS[job["mode"]]
        if job["mode"] == "restart":
            data = invoke(method, "segment", ("16", "direct"))
            for k in (1, 2, 3):
                part, target = f"cut{k}", f"resume{k}"
                before = invoke(method, "segment", (str(k), part))
                last = before.splitlines()[-1].split()
                require(last[:2] == [b"LOCAL_EVENT", str(k).encode()]
                        and (int(last[16]) > 0) == (k > 1), "pending deposits")
                if k == 2:
                    for alt in (LOCAL + SPLIT, SHARED, WIDE):
                        invoke(alt, "resume", ("14", part, "wrong"), reject=True)
                after = invoke(method, "resume", (str(16-k), part, target))
                require(data == before + after and Path(target).read_bytes() == Path("direct").read_bytes(),
                        "restart trajectory")
        else:
            data = invoke(method)
        packed = gzip.compress(data, compresslevel=4, mtime=0)
        Path("trace.gz").write_bytes(packed)
        record.update(trace=sha(data), compressed=sha(packed), size=len(data))
    finally:
        Path("receipt.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n")


if __name__ == "__main__":
    run()
