"""One serial or MPI CLI schedule control, exclusively on Linux workers."""
import csv
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys


def require(good, label):
    if not good:
        raise ValueError(label)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def inventory(folder):
    return {p.name: digest(p) for p in folder.iterdir()}


def configure(checksum):
    require(sys.platform == "linux" and digest("plan.json") == checksum, "environment")
    plan = json.loads(Path("plan.json").read_bytes())
    n = plan["ranks"]
    require(all(digest(k) == v for k, v in plan["inputs"].items()), "control source")
    archive = b"".join(Path(p).read_bytes() for p in plan["parts"])
    require(sha256(archive).hexdigest() == plan["binary"]["gz"], "archive")
    binary = Path("solver")
    binary.write_bytes(gzip.decompress(archive))
    require(digest(binary) == plan["binary"]["raw"], "solver")
    binary.chmod(0o700)
    env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", UCX_TLS="self,sysv,tcp")
    env.pop("OPENMHD_FG20_FILE", None)
    if n > 1:
        import mpi_runtime
        lib = Path("runtime").resolve()
        env = mpi_runtime.environment(lib, env, wheels=plan["wheels"])
        env["LD_LIBRARY_PATH"] = str(lib/"lib/mpich")+":"+env["LD_LIBRARY_PATH"]
    launch = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n"]
    record = dict(plan=plan, plan_sha256=checksum, commands=[])
    return record, env, launch


def main(checksum):
    record, env, launch = configure(checksum)
    label, n = record["plan"]["label"], record["plan"]["ranks"]
    folder = Path("box")
    epochs = ["0.0100001", "0.0100002", "0.0100003"]
    schedule = ["--source-stops", ",".join(epochs)]
    altered = ["--source-stops", "0.0100001,0.01000025,0.0100003"]
    clock = []
    if n > 1:
        clock = (["--dark-blocks", "0.001", "8"] if label == "dark" else
                 ["--particle-blocks", "0.001", "8", "--wind-fraction", "0.25",
                  "--wind-loading", "2"])

    def invoke(end, flags, expected=None, peer=None):
        args = ["./solver", "stars-test-uv", "--dense", "4", end, "0.2", "box",
                "0.678", "0.1", "17"]+clock
        if peer is not None:
            cmd = launch+["1"]+args+flags+[":", "-n", "1"]+args+peer
        elif n > 1:
            cmd = launch+[str(n)]+args+flags
        else:
            cmd = args+flags
        p = sp.run(cmd, stdout=sp.PIPE, stderr=sp.STDOUT, env=env, timeout=360)
        with Path("progress").open("ab") as out:
            out.write(p.stdout)
        text = p.stdout.decode(errors="replace")
        print(text[-700:], flush=True)
        record["commands"].append(dict(argv=cmd, status=p.returncode, rejection=expected))
        require("panicked" not in text and "STOPPED" not in text, "unexpected solver stop")
        if expected is not None:
            require(p.returncode and expected in text, expected)
        else:
            require(p.returncode == 0 and "COMPLETE" in text, "solver history")
            if n > 1:
                ranks = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
                require(sorted(int(k) for k, _ in ranks) == list(range(n))
                        and len({pid for _, pid in ranks}) == n, "MPI identities")

    ordered = "source stops must increase"
    bounds = "source stops must follow"
    bad = {
        "missing": (["--source-stops"], "missing source stops"),
        "repeated": (["--source-stops", "0.0100001,0.0100001,0.0100003"], ordered),
        "descending": (["--source-stops", "0.0100002,0.0100001,0.0100003"], ordered),
        "nan": (["--source-stops", "NaN,0.0100003"], ordered),
        "above": (["--source-stops", "0.0100003,1.1"], ordered),
        "double": (schedule+schedule, "duplicate source stops"),
        "start": (["--source-stops", "0.01,0.0100003"], bounds),
        "end": (["--source-stops", "0.0100001,0.0100004"], bounds),
        "syntax": (["--source-stops", "x,0.0100003"], "invalid source stop"),
    }
    if label in bad:
        invoke(epochs[-1], *bad[label])
        require(not folder.exists(), "rejection after initialization")
    elif label == "rank":
        invoke(epochs[-1], schedule, "different cosmic-box arguments across ranks", altered)
        require(not folder.exists(), "rank mismatch after initialization")
    elif label in ("changed", "omitted", "tampered"):
        invoke(epochs[0], schedule)
        if label == "tampered":
            (folder/"source-stops.txt").write_text("wrong\n")
        before = inventory(folder)
        flags = {"changed": altered, "omitted": [], "tampered": schedule}[label]
        invoke(epochs[-1], flags, "source-stops receipt mismatch")
        require(before == inventory(folder), "restart rejection mutated output")
    else:
        layout, _, mode = label.partition("-")
        if mode == "legacy":
            for a in epochs:
                invoke(a, [])
        else:
            require(mode in ("resume", "full") or layout == "dark", "control name")
            if mode == "resume":
                invoke(epochs[0], schedule)
            invoke(epochs[-1], schedule)
        with (folder/"sources.tsv").open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        require([float(r["a"]) for r in rows] == list(map(float, epochs))
                and [int(r["step"]) for r in rows] == [1, 2, 3], "three accepted epochs")
        files = inventory(folder)
        require(files["restart.bin"] == files["a-0.0100003.bin"], "final snapshot")
        if mode == "legacy":
            require("source-stops.txt" not in files, "legacy receipt")
        else:
            require((folder/"source-stops.txt").read_text().split() == ["C3STOPS1"]+epochs,
                    "canonical stops")
        record["outputs"] = {k: v for k, v in files.items() if k.endswith(".tsv")
                             or k in ("restart.bin", "radiation.txt")}
    record.update(passed=True, progress=digest("progress"))
    Path("result.json").write_text(json.dumps(record, sort_keys=True, indent=2)+"\n")
    print("Verified", digest("result.json"))


if __name__ == "__main__":
    main(sys.argv[1])
