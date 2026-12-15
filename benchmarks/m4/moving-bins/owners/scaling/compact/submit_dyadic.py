"""Submit the two reference solutions and their four dependent runs."""
from pathlib import Path
import subprocess
import sys

from dyadic import CASES


def main():
    build = int(sys.argv[1])
    with Path("dyadic.jobs").open("x") as book:
        def queue(case, *references):
            _, ranks, workers = CASES[case]
            nodes = min(2, ranks)
            parents = references or [build]
            command = ["sbatch", "--parsable", f"--job-name=dyadic-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", "--kill-on-invalid-dep=yes",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}", "--dependency=afterok:"+":".join(map(str, parents)),
                       "dyadic.sh", case, *[f"dyadic-{job}" for job in references]]
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, *parents, file=book, flush=True)
            print(case, job, flush=True)
            return job

        gas = queue("gas")
        wave = queue("s8")
        queue("irregular", gas)
        queue("small", wave)
        prefix = queue("prefix", gas)
        queue("restart", gas, prefix)


if __name__ == "__main__":
    main()
