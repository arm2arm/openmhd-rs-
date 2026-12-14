"""Submit each independent smooth trajectory, with per-case refinement dependencies."""
import argparse
from pathlib import Path
import subprocess
import sys

from audit import LEVELS, METHODS, MOTIONS


def submit(node, case, level, after):
    command = ["sbatch", "--parsable", f"--nodelist={node}",
               f"--job-name=smooth-{case}-{level}", "--kill-on-invalid-dep=yes"]
    if after:
        command.append(f"--dependency=afterok:{after}")
    command.extend([str(Path(__file__).with_name("slurm.sh")), case, str(level), sys.executable])
    return int(subprocess.check_output(command, text=True).split(";")[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", type=int)
    args = parser.parse_args()
    if args.first == args.second:
        parser.error("two distinct nodes required")
    with Path("smooth.jobs").open("x") as book:
        for i, method in enumerate(METHODS):
            for j, motion in enumerate(MOTIONS):
                case = f"{motion}-{method}"
                after = args.afterok
                for level in LEVELS:
                    job = submit((args.first, args.second)[(i+j) % 2], case, level, after)
                    print(job, case, level, after or 0, file=book, flush=True)
                    after = job
