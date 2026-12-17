"""Run one Slurm allocation from a new directory next to the executable."""
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

FLAGS = """--peers --sync-rows --compact-lloyd --owner-proofs --local-lloyd
--local-sweeps --incident-supports --owner-columns --owner-lloyd --split-mean
--split-gas --owner-rollback --lloyd-close --incident-close --replay-planes
--owner-parent --stencil-open --compact-columns --writer-rates --owner-gas-close
--owner-close-matrix --owner-close-field --owner-close-inputs --owner-close-curl
--owner-close-tensors --rank-drift-metrics --owner-incidences --first-ring-keys""".split()
BASE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def image(path):
    data = path.read_bytes()
    require(data.startswith(b"OPENMHD-RESTART\0") and sha(data[:-32]) == data[-32:].hex(), "checkpoint seal")
    return data


def rows(path, key):
    return [s for s in path.read_text().splitlines() if s.startswith(key + " ")]


def launch(name, side, stage, method, prefix, reader):
    ranks = int(os.environ["SLURM_NTASKS"])
    workers = int(os.environ["SLURM_CPUS_PER_TASK"])
    nodes = int(os.environ["SLURM_JOB_NUM_NODES"])
    require(nodes in (1, 2) and ranks % nodes == 0, "layout")
    require(side in (4, 8) and stage in ("serial", "prefix", "resume", "full"), "case")
    require((ranks == 1) == (stage == "serial"), "serial rank")
    require(Path.cwd() == BASE / name and not any(Path.cwd().iterdir()), "fresh directory")
    exe = BASE / "driver"
    digest = sha(exe.read_bytes())
    require(digest == (BASE / "binary.sha256").read_text().split()[0], "MPI executable")
    run = [sys.executable, "-B", str(BASE / "case.py"), "child", str(exe)]
    source, before = "new", None
    opts = []
    bad = method in ("forged", "absent")
    if stage == "resume":
        p = BASE / prefix / "checkpoint"
        data = image(p)
        before = sha(data)
        source = str(p)
        if method == "forged":
            body = bytearray(data[:-32])
            body[-1] ^= 1
            q = Path("forged")
            q.write_bytes(body + hashlib.sha256(body).digest())
            require(sha(image(q)) != before, "distinct resealed input")
            source = str(q.resolve())
        if method == "old":
            opts = ["--time-serial-restart"]
        else:
            require(method in ("collective", "forged", "absent"), "restart mode")
            opts = [f"--restart-reader={reader}"]
    else:
        require(method == "fresh" and reader == -1, "fresh mode")
    tail = ["irregular", "mixed", source, "pending" if stage == "prefix" else "end",
            "checkpoint", "forced" if ranks == 1 else "assembly"]
    if side == 8:
        tail.append("8")
    if ranks == 1:
        cmd = run + ["serial"] + tail
    else:
        cmd = (["mpirun", "-np", str(ranks), "--map-by", f"ppr:{ranks//nodes}:node:PE={workers}",
                "--rank-by", "slot", "--bind-to", "core"] + run + [str(workers)] + FLAGS + opts + tail)
    start = time.monotonic_ns()
    run = subprocess.run(cmd, timeout=800)
    elapsed = time.monotonic_ns() - start
    doc = dict(name=name, side=side, stage=stage, mode=method, workers=workers, nodes=nodes,
               binary=digest, source=(BASE / "revision").read_text().strip(),
               runner=sha(Path(__file__).read_bytes()), job=os.environ["SLURM_JOB_ID"],
               elapsed_ns=elapsed, before=before, reader=reader, ranks=[])
    if bad:
        logs = [p.read_text() for p in Path.cwd().glob("run-*.log")]
        expected = ("invalid moving checkpoint reader" if method == "absent" else
                    "MPI ranks disagree on the input generation or work ownership")
        require(run.returncode > 0 and not Path("checkpoint").exists(), "no published state")
        require(any(expected in s for s in logs), "known collective rejection")
        require(not any(rows(p, "TICK") or rows(p, "RESUME") for p in Path.cwd().glob("run-*.txt")), "no continuation")
        doc.update(rejection=expected, exit=run.returncode, log_hashes=sorted(sha(s.encode()) for s in logs))
        if method == "forged":
            doc["changed"] = sha(image(Path("forged")))
    else:
        run.check_returncode()
        data = image(Path("checkpoint"))
        doc.update(checkpoint=sha(data), size=len(data))
        audit(doc, ranks, data)
    packed = json.dumps(doc, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    Path("records.gz").write_bytes(gzip.compress(packed, mtime=0))
    print(name, doc.get("checkpoint", "rejected"), elapsed, sha(packed), flush=True)


def audit(doc, ranks, data):
    workers, nodes, side = doc["workers"], doc["nodes"], doc["side"]
    start = 2 if doc["stage"] == "resume" else 0
    stop = 2 if doc["stage"] == "prefix" else 16
    serial = BASE / f"serial{side}"
    expected = rows(serial / "run-0.txt", "TICK")
    if start:
        require(expected[1].split()[-1] == doc["before"], "serial parent")
    if stop == 16:
        require(data == image(serial / "checkpoint"), "serial checkpoint bytes")
    bindings = {}
    counts = [[0, 0] for _ in range(stop - start)]
    pending = 0
    for rank in range(ranks):
        node, cpus = json.loads(Path(f"binding-{rank}.json").read_bytes())
        used = bindings.setdefault(node, set())
        require(len(set(cpus)) == len(cpus) == workers and not used.intersection(cpus), "CPU binding")
        used.update(cpus)
        out, log = Path(f"run-{rank}.txt"), Path(f"run-{rank}.log")
        trace, resume = rows(out, "TICK"), rows(out, "RESUME")
        timers = rows(log, "RESTART") + rows(log, "SERIAL_RESTART")
        cost = rows(log, "COST")
        require(len(trace) == stop - start and trace[-1].split()[-1] == sha(data), "update count")
        require(len(resume) == len(timers) == int(start > 0) and len(cost) == 1, "instrumentation")
        if start:
            pending += int(resume[0].split()[3])
        for i, line in enumerate(trace):
            row = line.split()
            ref = expected[start + i].split()
            require(len(row) == 20 and row[1:3] == [str(rank), str(i+1)], "update ID")
            require(row[8:] == ref[8:] and all(math.isfinite(float(x)) for x in row[8:-1]), "serial trace")
            require(min(map(float, row[14:16])) > 0, "density and pressure")
            require(all(0 <= float(x) <= b for x, b in zip(row[16:19], (1e-12, 1e-10, 1e-9))), "diagnostics")
            for j in range(2):
                counts[i][j] += int(row[3+j])
        doc["ranks"].append(dict(node=list(bindings).index(node), cpus=cpus, trace=trace, resume=resume,
                                 timing=timers, cost=cost[0], log=sha(log.read_bytes()), out=sha(out.read_bytes())))
    require(len(bindings) == nodes and all(len(s)*nodes == ranks*workers for s in bindings.values()), "node split")
    require(counts == [list(map(int, row.split()[3:5])) for row in expected[start:stop]], "active ledgers")
    if start:
        require(pending == int(expected[1].split()[4]) > 0, "pending restart balance")


if __name__ == "__main__":
    name, side, stage, method, prefix, reader = sys.argv[1:]
    launch(name, int(side), stage, method, prefix, int(reader))
