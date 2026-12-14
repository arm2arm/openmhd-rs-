"""Collect an independent Slurm rerun into a new, plot-ready archive."""
import argparse
import gzip
import json
from pathlib import Path

from replay_scaling import DEFAULT, HERE, ROOT, SOURCE, checked, layout, pack, require, sha, verify


def collect(folder, output):
    # Reuse the registered analysis and protocol, never the old times,
    # CPU locations, job IDs, compiler identity or endpoint digests.
    protocol = json.loads((DEFAULT / "checks.json").read_bytes())
    tools = protocol["tools"].copy()
    require(all(sha(ROOT/name) == ref for name, ref in tools.items()), "analysis changed")
    for name in ("slurm.sh", "run.py", "submit.py"):
        require(sha(folder/name) == sha(HERE/name), "runner changed")
    require((folder/"revision").read_text().strip() == SOURCE, "wrong revision")
    binary = sha(folder/"driver")
    toolchain = (folder/"toolchain").read_text().splitlines()
    require(len(toolchain) == 3 and all(toolchain), "incomplete toolchain")
    jobs = {}
    runs = []
    for line in (folder/"scaling.jobs").read_text().splitlines():
        job, side, ranks, workers, *after = map(int, line.split())
        require(job > 0 and job not in jobs, "duplicate job ID")
        log = (folder/f"scale-{job}.log").read_text().splitlines()
        require(log.count(f"COMPLETE {job}") == 1, "incomplete Slurm job")
        path = folder/f"scale-{job}"
        run = pack(path)
        require(run["job"] == job and layout(run) == (side, ranks, workers), "job identity")
        require(run["binary"] == binary and run["toolchain"] == toolchain, "driver changed")
        jobs[job] = after
        runs.append(run)

    results = verify(runs)
    for run in runs:
        job = run["job"]
        # verify() has already restricted the allowed trial names.
        for tag, trial in run["runs"].items():
            require(sha(folder/f"scale-{job}"/tag) == trial["checkpoint"], "changed native file")

    output.mkdir()
    hashes = {}
    for run in runs:
        path = output/f"{run['job']}.json.gz"
        body = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
        path.write_bytes(gzip.compress(body, mtime=0))
        hashes[path.name] = sha(path)
    manifest = dict(source=SOURCE, binary=binary, toolchain=toolchain, tools=tools,
                    plan=protocol["plan"], runner_commit=protocol["runner_commit"],
                    dependencies=jobs, hashes=hashes, results=results)
    (output/"checks.json").write_text(json.dumps(manifest, indent=2, sort_keys=True,
                                                allow_nan=False)+"\n")
    return checked(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Slurm submission directory")
    parser.add_argument("output", type=Path, help="new directory for verified results")
    args = parser.parse_args()
    print(len(collect(args.folder, args.output)), "verified layouts including serial")
