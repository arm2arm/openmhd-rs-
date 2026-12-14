"""Launch paired controls and a replay before refining the force interval."""
import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def launch(mode, host, after, *args):
    audit = mode == "audit"
    name = "flow-"+("-".join((mode, args[0])) if audit else "-".join((mode, *args)))
    command = ["sbatch", "--parsable", "--nodes=1", "--ntasks=1", f"--nodelist={host}",
               f"--job-name={name}", "--cpus-per-task="+("1" if audit else "4"),
               "--time=00:20:00", "--mem="+("2G" if audit else "12G")]
    if after:
        command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
    command += [str(HERE/"slurm.sh"), mode, *args]
    return int(subprocess.check_output(command, text=True).split(";")[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--afterok", type=int, nargs="+", default=[])
    args = parser.parse_args()
    if args.first == args.second or sys.version_info < (3, 11):
        parser.error("use distinct nodes and Python 3.11 or newer")
    after = args.afterok
    with Path("flow.jobs").open("x") as book:
        for level in ("1", "2", "4"):
            group = []
            for i, method in enumerate(("cic", "direct", "tsc32", "tsc64")):
                for j, mode in enumerate(("live", "live-flow")):
                    host = (args.first, args.second)[(i+j) % 2]
                    job = launch(mode, host, after, method, level)
                    print(job, mode, method, level, *after, file=book, flush=True)
                    group.append(job)
            gate = launch("audit", args.first, group, level, sys.executable)
            print(gate, "audit", "all", level, *group, file=book, flush=True)
            after = [gate]
            print(level, *group, gate, flush=True)
