"""Submit two serial references, the fault control and their dependent pairs."""
import argparse
from pathlib import Path
import subprocess

from compact_run import CASES, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", nargs="+", type=int, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--owner-proofs", action="store_true")
    mode.add_argument("--local-lloyd", action="store_true")
    options = parser.parse_args()
    require(options.first != options.second, "distinct hosts")
    pair = options.first + "," + options.second
    with Path("lloyd.jobs").open("x") as book:
        def queue(case, after, *references):
            side, ranks, workers = CASES.get(case, (0, 4, 1))
            host = pair if ranks > 1 else options.second if side == 4 else options.first
            nodes = 1 if ranks == 1 else 2
            command = ["sbatch", "--parsable", f"--job-name=lloyd-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", f"--nodelist={host}",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}"]
            if after:
                command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
            command.append("lloyd.sh")
            if options.local_lloyd:
                command.append("--local-lloyd")
            elif options.owner_proofs:
                command.append("--owner-proofs")
            command += [case, *[f"lloyd-{j}" for j in references]]
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, *after, file=book, flush=True)
            print(case, job, flush=True)
            return job

        control = queue("direct", options.afterok)
        small = queue("s8", options.afterok)
        gas = queue("gas", options.afterok)
        queue("small", [small, control], small)
        queue("irregular", [gas, control], gas)
        prefix = queue("prefix", [gas, control], gas)
        queue("restart", [prefix], gas, prefix)


if __name__ == "__main__":
    main()
