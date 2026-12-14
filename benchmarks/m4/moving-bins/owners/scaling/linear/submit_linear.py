"""Queue paired fits comparisons behind successful Rust builds and failure controls."""
import argparse
from pathlib import Path
import subprocess

from linear_run import CASES, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", nargs=2, type=int, required=True)
    options = parser.parse_args()
    require(options.first != options.second, "distinct hosts")
    pair = options.first + "," + options.second
    with Path("linear.jobs").open("x") as book:
        def queue(case, after, *references):
            side, ranks, workers = CASES.get(case, (0, 4, 1))
            host = pair if ranks > 1 else options.second if side == 4 else options.first
            nodes = 1 if ranks == 1 else 2
            command = ["sbatch", "--parsable", f"--job-name=linear-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", f"--nodelist={host}",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}"]
            if after:
                command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
            command += ["linear.sh", case, *[f"linear-{j}" for j in references]]
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, *after, file=book, flush=True)
            print(case, job, flush=True)
            return job

        controls = [queue(tag, options.afterok) for tag in ("direct", "relay")]
        small = queue("s8", options.afterok)
        gas = queue("gas", options.afterok)
        passed = queue("small", [small, *controls], small)
        irregular = queue("irregular", [gas, *controls], gas)
        prefix = queue("prefix", [gas, *controls], gas)
        restart = queue("restart", [prefix], gas, prefix)
        big = queue("s16", [passed, irregular, restart])
        # Each pair uses eight cores per node. Start on disjoint cores.
        for first, last in (("r16", "r2"), ("r8", "r4")):
            job = queue(first, [big], big)
            queue(last, [job], big)


if __name__ == "__main__":
    main()
