"""Equal-core MPI/Rayon comparison on the switched 8^3 wave, one job per layout."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    base = Path.cwd()
    ranks = int(os.environ["SLURM_NTASKS"])
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    if ranks not in (2, 4, 8, 16) or ranks*threads != 16:
        raise ValueError("use 16 cores on two nodes")
    out = base/("team-"+os.environ["SLURM_JOB_ID"])
    out.mkdir()
    driver = base/"driver"
    report = dict(job=int(os.environ["SLURM_JOB_ID"]), source=(base/"revision").read_text().strip(),
                  ranks=ranks, threads=threads, runner=sha(Path(__file__)), binary=sha(driver), runs=[])
    # Compare every rank against the same-build serial control from
    # a completed paired run. Alternate first method between repeats.
    reference = Path(sys.argv[1]).resolve()
    trace = (reference/"serial-0.txt").read_text().splitlines()
    if len(trace) != 16 or sha(reference/"serial") != trace[-1].split()[-1]:
        raise ValueError("invalid serial checkpoint")
    for repeat in range(3):
        policies = ("stencil", "projection")
        for method in (policies if repeat % 2 == 0 else policies[::-1]):
            tag = f"{method}-{repeat}"
            launch = ["srun", "--exact", "--nodes=2", "--mpi=pmix_v4", "--cpu-bind=cores",
                      "--kill-on-bad-exit=1", f"--ntasks={ranks}", f"--ntasks-per-node={ranks//2}",
                      f"--cpus-per-task={threads}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                      sys.executable, "-B", str(base/"affinity.py"), str(driver), str(threads),
                      "wave", "switch", "new", "end", tag, method]
            start = time.monotonic()
            subprocess.run(launch, cwd=out, check=True, timeout=300)
            seconds = time.monotonic()-start
            if (out/tag).read_bytes() != (reference/"serial").read_bytes():
                raise ValueError(f"{tag} final bytes")
            for rank in range(ranks):
                lines = (out/f"{tag}-{rank}.txt").read_text().splitlines()
                if [v.split()[8:] for v in lines] != [v.split()[8:] for v in trace]:
                    raise ValueError(f"{tag} rank {rank} diverged")
            print(tag, seconds, sha(out/tag), flush=True)
            report["runs"].append(dict(name=tag, seconds=seconds, checkpoint=sha(out/tag)))
    (out/"team.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")


if __name__ == "__main__":
    run()
