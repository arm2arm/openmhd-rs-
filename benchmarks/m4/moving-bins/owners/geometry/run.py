"""Run matched moving clock controls or one part of the irregular MPI comparison."""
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
    require(mode in ("serial", "assembly", "clip", "prefix", "restart", "gas", "wave"), "phase")
    problem = mode if mode in ("wave", "gas") else "irregular"
    base = Path.cwd()
    driver = base / "driver"
    job = int(os.environ["SLURM_JOB_ID"])
    tasks = int(os.environ["SLURM_NTASKS"])
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    dims = {"serial": (1, 1), "prefix": (2, 1)}
    require((tasks, threads) == dims.get(mode, (4, 2)), "unexpected team")
    out = base / f"wave-{job}"
    out.mkdir()
    report = dict(job=job, phase=mode, problem=problem, source=(base / "revision").read_text().strip(),
                  toolchain=(base / "toolchain").read_text().splitlines(), binary=sha(driver),
                  runner=sha(Path(__file__)), runs={})
    seed = "new"
    if mode == "restart":
        folder = Path(args[0]).resolve()
        proof = json.loads((folder / "run.json").read_bytes())
        seed = str(folder / "prefix")
        require(proof["phase"] == "prefix" and all(proof[k] == report[k]
                for k in ("problem", "source", "runner", "binary", "toolchain")), "wrong restart input")
        require(sha(Path(seed)) == proof["runs"]["prefix"]["checkpoint"], "wrong restart digest")
        report["prefix"] = proof["job"]
    schedule = [mode] if problem == "irregular" else ["serial", "assembly", "clip"]
    for tag in schedule:
        serial = tag == "serial"
        clipped = tag not in ("serial", "assembly")
        ranks, workers, nodes = (1, 1, 1) if serial else (tasks, threads, 2)
        launch = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                  f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                  f"--ntasks-per-node={ranks // nodes}", f"--error={tag}-%t.log",
                  f"--output={tag}-%t.txt", sys.executable, "-B", str(base / "affinity.py"),
                  str(driver), "serial" if serial else str(workers)]
        if clipped:
            launch.append("--clip")
        launch += [problem, "switch" if problem == "wave" else "mixed", seed,
                   "pending" if tag == "prefix" else "end", tag, "forced" if serial else "assembly"]
        start = time.monotonic()
        subprocess.run(launch, cwd=out, check=True, timeout=1200)
        seconds = time.monotonic() - start
        digest = sha(out / tag)
        length = {"prefix": 2, "restart": 14}.get(tag, 16)
        ref = tag if problem == "irregular" else "serial"
        target = (out / f"{ref}-0.txt").read_text().splitlines()
        if tag == "restart":
            target = target[1:]
        require(len(target) == length and target[-1].split()[-1] == digest, "incomplete checkpoint")
        if problem != "irregular":
            require((out / tag).read_bytes() == (out / "serial").read_bytes(), "final bytes")
        seen = set()
        totals = [0]*length
        for r in range(ranks):
            log = (out / f"{tag}-{r}.txt").read_text().splitlines()
            if tag == "restart":
                require(log.pop(0).startswith(f"RESUME {r} "), "no pending restore")
            require([line.split()[8:] for line in log] == [line.split()[8:] for line in target],
                    f"{tag} rank {r} trajectory differs")
            raw = (out / f"{tag}-{r}.log").read_text().splitlines()
            pins = json.loads(raw[0].split(" ", 1)[1])
            mask = {(pins["node"], cpu) for cpu in pins["cpus"]}
            require(len(mask) == workers and not mask & seen, f"{tag} shared CPU")
            seen.update(mask)
            counts = [line.split() for line in raw if line.startswith("CLIP ")]
            require(len(counts) == (0 if serial else length), "clipping census")
            for k, row in enumerate(counts):
                require(list(map(int, row[1:3])) == [r, k+1], "clip rank or step")
                totals[k] += int(row[3])
        expected = 64 if clipped and problem == "irregular" else 0
        require(set(totals) == {expected} and len({node for node, cpu in seen}) == nodes,
                "ownership count or node placement")
        report["runs"][tag] = dict(ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                                   clipped=clipped, seconds=seconds, checkpoint=digest)
        print(tag, ranks, workers, seconds, digest, flush=True)
    (out / "run.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    main()
