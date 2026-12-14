"""Queue the registered campaign in a staged Slurm directory on two nodes."""
import argparse
from pathlib import Path
import subprocess

from run import LAYOUTS, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first_node")
    parser.add_argument("second_node")
    parser.add_argument("--afterok", type=int, nargs="+", default=[])
    args = parser.parse_args()
    require(args.first_node != args.second_node, "two different hosts are required")
    pair = args.first_node + "," + args.second_node
    for name in ("slurm.sh", "run.py", "affinity.py", "ohpc.sh", "revision",
                 "inputs.sha256", "scaling.sha256"):
        require(Path(name).is_file(), f"missing {name}")
    book = Path("scaling.jobs")
    with book.open("x") as f:
        def queue(side, ranks, workers, after, serial=None):
            reference = serial is None
            if not reference:
                require((ranks, workers) in LAYOUTS[side], "unregistered configuration")
            nodes = 1 if reference else 2
            name = f"scale-{side}-{ranks}x{workers}"
            host = (args.first_node if side == 8 else args.second_node) if reference else pair
            command = ["sbatch", "--parsable", f"--job-name={name}", "--time=00:20:00",
                       f"--mem={6+ranks}G", f"--nodes={nodes}", f"--nodelist={host}",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}"]
            if after:
                command += ["--kill-on-invalid-dep=yes", "--dependency=afterok:"+":".join(map(str, after))]
            command += ["slurm.sh", str(side)]
            if not reference:
                command.append(f"scale-{serial}")
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, side, ranks, workers, *after, file=f, flush=True)
            print(name, job, flush=True)
            return job

        small = queue(8, 1, 1, args.afterok)
        large = queue(16, 1, 1, args.afterok)
        controls = [queue(8, r, w, [small], small) for r, w in LAYOUTS[8]]
        ready = [large, *controls]
        # Two independent sequences, each using at most eight cores on
        # each host. Run the full-width jobs after both sequences finish.
        group = [queue(16, 2, t, ready, large) for t in (1, 2, 4)]
        many = queue(16, 16, 1, ready, large)
        threads = queue(16, 2, 8, [many], large)
        half = queue(16, 4, 4, group, large)
        eight = queue(16, 8, 2, [threads], large)
        wide = queue(16, 2, 16, [half, eight], large)
        queue(16, 4, 8, [wide], large)


if __name__ == "__main__":
    main()
