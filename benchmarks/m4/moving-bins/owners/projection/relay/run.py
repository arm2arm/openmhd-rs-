"""Run a two-node switching wave. Compare native files and each rank to serial."""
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
    require(mode in ("preflight", "serial", "measure"), "invalid phase")
    side = 8 if mode == "preflight" else 16
    base = Path.cwd()
    driver = base / "driver"
    job = int(os.environ["SLURM_JOB_ID"])
    tasks = int(os.environ["SLURM_NTASKS"])
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    out = base / f"wave-{job}"
    out.mkdir()
    report = dict(job=job, phase=mode, side=side, source=(base / "revision").read_text().strip(),
                  toolchain=(base / "toolchain").read_text().splitlines(),
                  binary=sha(driver), runner=sha(Path(__file__)), runs={})
    if mode == "measure":
        require(tasks >= 4 and tasks % 2 == 0 and tasks * threads == 16, "use 16 cores")
        reference = Path(args[0]).resolve()
        proof = json.loads((reference / "run.json").read_bytes())
        require(proof["phase"] == "serial" and all(proof[k] == report[k]
                for k in ("side", "binary", "source", "runner", "toolchain")), "wrong serial run")
        require(sha(reference / "serial") == proof["runs"]["serial"]["checkpoint"], "wrong serial file")
        report["reference"] = proof["job"]
        # Alternate delivery order. Keep the common correction in the comparison.
        schedule = [(f"{policy}{i}", tasks, policy) for i in range(3)
                    for policy in (("stencil", "direct", "relay") if i != 1
                                   else ("relay", "direct", "stencil"))]
    else:
        reference = out
        schedule = [("serial", 1, "forced")]
        if mode == "preflight":
            require(tasks == 16 and threads == 1, "use 16 ranks")
            schedule += [("direct", tasks, "direct"), ("relay", tasks, "relay"),
                         ("prefix", 4, "relay"), ("restart", tasks, "relay")]

    for tag, ranks, policy in schedule:
        nodes = min(2, ranks)
        count = 1 if ranks == 1 else threads
        launch = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores",
                  "--kill-on-bad-exit=1", f"--cpus-per-task={count}", f"--nodes={nodes}",
                  f"--ntasks={ranks}", f"--ntasks-per-node={ranks // nodes}",
                  f"--error={tag}-%t.log", f"--output={tag}-%t.txt", sys.executable, "-B",
                  str(base / "affinity.py"), str(driver), "serial" if ranks == 1 else str(count),
                  "wave", "switch", "prefix" if tag == "restart" else "new",
                  "pending" if tag == "prefix" else "end", tag, policy]
        if side == 16:
            launch.append(str(side))
        start = time.monotonic()
        subprocess.run(launch, cwd=out, check=True, timeout=600)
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
            first = (out / f"{tag}-{rank}.log").read_text().splitlines()[0]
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
