"""Queue paired synchronization runs with two concurrent comparisons on 16 cores each."""
import argparse
from pathlib import Path
import subprocess

from sync_run import CASES, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", nargs="+", type=int, required=True)
    parser.add_argument("--suite", type=int, required=True)
    options = parser.parse_args()
    require(options.first != options.second, "distinct hosts")
    pair = options.first + "," + options.second
    with Path("sync.jobs").open("x") as book:
        def queue(case, after, *references):
            side, ranks, workers = CASES.get(case, (0, 4, 1))
            host = pair if ranks > 1 else options.second if side == 4 else options.first
            nodes = 1 if ranks == 1 else 2
            command = ["sbatch", "--parsable", f"--job-name=sync-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", f"--nodelist={host}",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}"]
            if after:
                command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
            command += ["sync.sh", case, *[f"sync-{j}" for j in references]]
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, *after, file=book, flush=True)
            print(case, job, flush=True)
            return job

        control = queue("direct", options.afterok)
        small = queue("s8", options.afterok)
        gas = queue("gas", options.afterok)
        passed = queue("small", [small, control], small)
        irregular = queue("irregular", [gas, control], gas)
        prefix = queue("prefix", [gas, control], gas)
        restart = queue("restart", [prefix], gas, prefix)
        big = queue("s16", [passed, irregular, restart, options.suite])
        # Each allocation requests eight physical cores per node.
        for first, second in ((16, 2), (8, 4)):
            done = queue(f"r{first}", [big], big)
            queue(f"r{second}", [done], big)


if __name__ == "__main__":
    main()
