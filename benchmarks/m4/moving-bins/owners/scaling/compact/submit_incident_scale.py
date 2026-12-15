"""One serial reference followed by paired jobs on separate two-node allocations."""
from pathlib import Path
import subprocess
import sys

from incident_scale import CASES, LAYOUTS, TRIALS, require


def main():
    build = int(sys.argv[1])
    require(Path(f"build-{build}.log").read_text().splitlines()[-1] == f"COMPLETE {build}",
            "missing verified build")
    with Path("scale.jobs").open("x") as book:
        def queue(case, trial, parent, predecessor=None):
            _, ranks, workers = CASES[case]
            nodes = min(2, ranks)
            command = ["sbatch", "--parsable", f"--job-name=scale-{case}-{trial}", "--time=00:24:00",
                       "--mem=18G", f"--nodes={nodes}", "--kill-on-invalid-dep=yes",
                       f"--ntasks={ranks}", f"--ntasks-per-node={ranks//nodes}",
                       f"--cpus-per-task={workers}",
                       "incident_scale.sh", case, str(trial)]
            if ranks > 1:
                command.insert(2, f"--dependency=afterok:{predecessor or parent}")
                command.append(f"scale-{parent}")
            job = int(subprocess.check_output(command, text=True).strip().split(";")[0])
            print(job, case, trial, parent, predecessor or parent, file=book, flush=True)
            print(case, trial, job, flush=True)
            return job

        serial = queue("s16", 0, build)
        # At most two 16-core allocations can share the two 48-core nodes
        # with the six independent wave cases. Verify placement in each run.
        lanes = [serial, serial]
        for trial in TRIALS:
            for i, case in enumerate(LAYOUTS):
                lanes[(i+trial)%2] = queue(case, trial, serial, lanes[(i+trial)%2])


if __name__ == "__main__":
    main()
