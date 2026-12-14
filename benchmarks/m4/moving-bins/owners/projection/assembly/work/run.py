"""Measure both Peano–Hilbert weighting rules with the same distributed operators."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def main():
    mode, *args = sys.argv[1:]
    require(mode in ("wave", "gas", "serial", "measure"), "invalid phase")
    problem = "gas" if mode == "gas" else "wave"
    side = 16 if mode in ("serial", "measure") else 8
    base = Path.cwd()
    driver = base / "driver"
    job = int(os.environ["SLURM_JOB_ID"])
    tasks = int(os.environ["SLURM_NTASKS"])
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    out = base / f"wave-{job}"
    out.mkdir()
    report = dict(job=job, phase=mode, side=side, problem=problem, source=(base / "revision").read_text().strip(),
                  toolchain=(base / "toolchain").read_text().splitlines(),
                  binary=sha(driver), runner=sha(Path(__file__)), runs={})
    if mode == "measure":
        require(tasks in (4, 8) and tasks * threads == 16, "use 16 cores")
        reference = Path(args[0]).resolve()
        proof = json.loads((reference / "run.json").read_bytes())
        require(proof["phase"] == "serial" and all(proof[k] == report[k]
                for k in ("side", "binary", "source", "runner", "toolchain")), "wrong serial run")
        require(sha(reference / "serial") == proof["runs"]["serial"]["checkpoint"], "wrong serial file")
        report["reference"] = proof["job"]
        # Each implementation goes first twice.
        modes = ["assembly", "work"]
        schedule = [(f"{policy}{i}", tasks, policy) for i in range(4)
                    for policy in (modes if i % 2 == 0 else modes[::-1])]
    else:
        reference = out
        schedule = [("serial", 1, "forced")]
        if mode in ("wave", "gas"):
            require(tasks == 8 and threads == 2, "use eight ranks of two")
            schedule += [("assembly", tasks, "assembly"), ("work", tasks, "work"),
                         ("prefix", 4, "work"), ("restart", tasks, "work")]

    for tag, ranks, policy in schedule:
        nodes = min(2, ranks)
        count = 1 if ranks == 1 else threads
        launch = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores",
                  "--kill-on-bad-exit=1", f"--cpus-per-task={count}", f"--nodes={nodes}",
                  f"--ntasks={ranks}", f"--ntasks-per-node={ranks // nodes}",
                  f"--error={tag}-%t.log", f"--output={tag}-%t.txt", sys.executable, "-B",
                  str(base / "affinity.py"), str(driver), "serial" if ranks == 1 else str(count),
                  problem, "switch" if problem == "wave" else "mixed", "prefix" if tag == "restart" else "new",
                  "pending" if tag == "prefix" else "end", tag, policy]
        if side == 16:
            launch.append(str(side))
        start = time.monotonic()
        subprocess.run(launch, cwd=out, check=True, timeout=900)
        seconds = time.monotonic() - start
        digest = sha(out / tag)
        lines = (reference / "serial-0.txt").read_text().splitlines()
        require(len(lines) == 16, "incomplete serial trajectory")
        expected = lines[2 if tag == "restart" else 0:2 if tag == "prefix" else None]
        require(digest == expected[-1].split()[-1], f"{tag} checkpoint digest differs")
        if tag != "prefix":
            require((out / tag).read_bytes() == (reference / "serial").read_bytes(),
                    f"{tag} final bytes differ")
        seen = set()
        for rank in range(ranks):
            log = (out / f"{tag}-{rank}.txt").read_text().splitlines()
            if tag == "restart":
                require(log.pop(0).startswith(f"RESUME {rank} "), "no pending restore")
            require([line.split()[8:] for line in log] == [line.split()[8:] for line in expected],
                    f"{tag} rank {rank} trajectory differs")
            records = (out / f"{tag}-{rank}.log").read_text().splitlines()
            first = records[0]
            if ranks > 1:
                phases = [line.split() for line in records if line.startswith("PHASE ")]
                require(len(phases) == len(expected) and all(int(row[3]) == count
                        for row in phases), f"{tag} worker count")
                matrices = [line.split() for line in records if line.startswith("MATRIX ")]
                for k, row in enumerate(matrices, 1):
                    _, owner, step, partial, *sizes = row
                    mixed = (k + (2 if tag == "restart" else 0)) % 4 != 0
                    require(int(step) == k and int(owner) == rank and len(sizes) == 3 and
                            min(map(int, sizes)) >= 0 and
                            int(partial) == int(mixed),
                            f"{tag} assembly mode or entry count")
                require(len(matrices) == len(expected), f"{tag} missing assembly census")
                if tag not in ("prefix", "restart"):
                    plans = [row.split() for row in records if row.startswith("PLAN ")]
                    closes = [row.split() for row in records if row.startswith("CLOSE ")]
                    require(len(plans) == 4 and len(closes) == 16, f"{tag} incomplete work log")
                    for w, plan in enumerate(plans):
                        rows = phases[4*w:4*w+3]
                        predicted = sum(int(p[5]) + int(p[6]) for p in rows)
                        commits = sum(int(c[4]) for c in closes[4*w:4*w+4])
                        require(int(plan[4]) == commits + (predicted if policy == "work" else 0),
                                f"{tag} rank {rank} forecast differs in window {w}")
            binding = json.loads(first.split(" ", 1)[1])
            mask = {(binding["node"], cpu) for cpu in binding["cpus"]}
            require(len(mask) == count and not mask & seen, f"{tag} shared CPU")
            seen.update(mask)
        require(len({node for node, cpu in seen}) == nodes, f"{tag} node count")
        report["runs"][tag] = dict(ranks=ranks, threads=count, policy=policy,
                                   seconds=seconds, checkpoint=digest)
        print(tag, ranks, count, seconds, digest, flush=True)
    (out / "run.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
