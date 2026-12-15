"""Submit the two reference solutions and their four dependent runs."""
import argparse
from pathlib import Path
import subprocess

from dyadic import CASES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=int)
    parser.add_argument("--one-pair", action="store_true",
                        help="After both serial jobs, allow only one two-node allocation at a time")
    args = parser.parse_args()
    build = args.build
    with Path("dyadic.jobs").open("x") as book:
        def queue(case, *references, wait_for=None):
            _, ranks, workers = CASES[case]
            nodes = min(2, ranks)
            # Extra scheduling dependencies never supply inputs. Keep the
            # scientific parents in the ledger and on the command line.
            parents = references or [build]
            after = list(parents)
            if args.one_pair and wait_for is not None and wait_for not in after:
                after.append(wait_for)
            command = ["sbatch", "--parsable", f"--job-name=dyadic-{case}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", "--kill-on-invalid-dep=yes",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}", "--dependency=afterok:"+":".join(map(str, after)),
                       "dyadic.sh", case, *[f"dyadic-{job}" for job in references]]
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, *parents, file=book, flush=True)
            print(case, job, flush=True)
            return job

        gas = queue("gas")
        wave = queue("s8")
        irregular = queue("irregular", gas, wait_for=wave)
        small = queue("small", wave, wait_for=irregular)
        prefix = queue("prefix", gas, wait_for=small)
        queue("restart", gas, prefix)


if __name__ == "__main__":
    main()
