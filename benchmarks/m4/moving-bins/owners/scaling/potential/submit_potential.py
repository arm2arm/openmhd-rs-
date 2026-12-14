"""Queue paired predictor comparisons behind successful Rust builds and failure controls."""
import argparse
from pathlib import Path
import subprocess

from potential_run import CASES, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", nargs="+", type=int, required=True)
    options = parser.parse_args()
    require(options.first != options.second, "distinct hosts")
    pair = options.first + "," + options.second
    with Path("potential.jobs").open("x") as book:
        def queue(case, after, *references):
            side, ranks, workers = CASES.get(case, (0, 4, 1))
            host = pair if ranks > 1 else options.second if side == 4 else options.first
            nodes = 1 if ranks == 1 else 2
            command = ["sbatch", "--parsable", f"--job-name=potential-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", f"--nodelist={host}",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}"]
            if after:
                command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
            command += ["potential.sh", case, *[f"potential-{j}" for j in references]]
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
        # Each allocation requests eight physical cores per node.
        for ranks in (16, 8, 4, 2):
            queue(f"r{ranks}", [big], big)


if __name__ == "__main__":
    main()
