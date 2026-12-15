"""Re-read raw MPI traces and native checkpoints before reducing them for CI."""
import gzip
import json
from pathlib import Path
import sys

from dyadic import CASES, ORDER, SOURCE, SUPPORT_SOURCE, capture, require, sha, summarize


def collect(base, revision=SOURCE):
    jobs = {}
    build = int((base/"build.job").read_text())
    for line in (base/"dyadic.jobs").read_text().splitlines():
        job, case, *parents = line.split()
        require(case in ORDER and case not in jobs, "duplicate or unknown job")
        require((base/f"dyadic-{job}.log").read_text().splitlines()[-1] == f"COMPLETE {job}",
                "missing Slurm completion")
        folder = base/f"dyadic-{job}"
        run = json.loads((folder/"run.json").read_bytes())
        require(run["job"] == int(job) and run["case"] == case and run["binary"] == sha(base/"driver")
                and run["affinity"] == sha(base/"affinity.py") and run["source"] == revision
                and run["toolchain"] == (base/"toolchain").read_text().splitlines(), "job identity")
        expected = [build] if CASES[case][1] == 1 else [run["serial"]]
        if case == "restart":
            expected.append(run["prefix"])
        require(list(map(int, parents)) == expected, "different Slurm dependencies")
        nodes = {}
        for tag, part in run["runs"].items():
            require(sha(folder/tag) == part["checkpoint"], "changed native file")
            require(part["reports"] == [capture(folder, tag, i, nodes) for i in range(part["ranks"])],
                    "changed rank evidence")
            if part["ranks"] > 1 and tag != "prefix":
                serial = base/f"dyadic-{run['serial']}"/"serial"
                require(serial.read_bytes() == (folder/tag).read_bytes(), "changed serial image")
        jobs[case] = run
    return jobs


def main():
    source, out = map(Path, sys.argv[1:])
    runner = sha(Path(__file__).with_name("dyadic.py"))
    require(runner == sha(source/"dyadic.py"), "different runner")
    revision = (source/"revision").read_text().strip()
    require(revision in (SOURCE, SUPPORT_SOURCE), "unexpected solver")
    runs = collect(source, revision)
    summary = summarize(runs, runner, revision)
    out.mkdir()
    raw = json.dumps(runs, allow_nan=False, separators=(",", ":")).encode()
    (out/"runs.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    (out/"summary.json").write_text(json.dumps(summary, allow_nan=False, indent=2)+"\n")
    for path in sorted(out.iterdir()):
        print(sha(path), path.name)


if __name__ == "__main__":
    main()
