"""Fixed 16-core comparison of incident and dense vertex supports on 16³ cells."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from dyadic import CASES, SUPPORT_SOURCE, capture, check, compare, require, sha

LAYOUTS = ("r4", "r8", "r2", "r16")
TRIALS = range(3)


def order(case, trial):
    if case == "s16":
        require(trial == 0, "serial trial")
        return ["serial"]
    require(case in LAYOUTS and trial in TRIALS, "unknown layout or repetition")
    forward = (trial + CASES[case][1].bit_length()) % 2 == 1
    return ["shared", "incident"] if forward else ["incident", "shared"]


def placement():
    """Only record aggregate CPU counts, never host or account names."""
    partition = os.environ["SLURM_JOB_PARTITION"]

    def demand():
        rows = subprocess.check_output(["squeue", "-h", "-r", "-p", partition, "-t",
                                        "RUNNING,COMPLETING", "-o", "%C"], text=True).split()
        return sum(map(int, rows))

    for _ in range(3):
        before = demand()
        rows = subprocess.check_output(["sinfo", "-N", "-h", "-p", partition, "-o", "%C"],
                                       text=True).split()
        used = sum(int(s.split("/")[0]) for s in rows)
        capacity = sum(int(s.split("/")[-1]) for s in rows)
        after = demand()
        if before == after:
            return [after, used, capacity]
        time.sleep(0.5)
    raise RuntimeError("unstable Slurm census")


def acceptable(sample, cores):
    requested, used, capacity = sample
    return cores <= requested == used <= capacity


def checked_run(args, out, cores):
    samples = [placement()]
    require(acceptable(samples[0], cores), "jobs share cores before launch")
    start = time.monotonic()
    with subprocess.Popen(args, cwd=out) as job:
        try:
            while True:
                try:
                    code = job.wait(timeout=12)
                    break
                except subprocess.TimeoutExpired:
                    if time.monotonic()-start > 600:
                        raise TimeoutError("wave step timeout")
                    samples.append(placement())
            seconds = time.monotonic()-start
        except BaseException:
            job.kill()
            raise
    require(code == 0, "wave launch failed")
    samples.append(placement())
    require(all(acceptable(s, cores) for s in samples), "jobs share cores during run")
    return seconds, samples


def measure(case, trial, tag, part):
    samples = part["allocation"]
    require(len(samples) >= 2 and all(acceptable(s, part["ranks"]*part["threads"]) for s in samples),
            "overlapping or incomplete CPU census")
    trace, cuts, item = check(case, tag, part, True, order=order(case, trial))
    require(len(trace[0]) == 16 and len(trace[1]) == 4, "incomplete wave")
    if case != "s16":
        require(item["swept"] == 16*3*16**3 and all(int(row[12]) <= 3*16**3
                for row in (v.split() for v in part["reports"][0]["trace"])), "wrong mesh size")
        if tag == "incident":
            require(item["mixed_ticks"] == 12, "wrong closure count")
    peaks = []
    for r in part["reports"]:
        row, = [s.split() for s in r["diagnostics"] if s.startswith("COST ")]
        require(int(row[3]) > 0, "missing high-water mark")
        peaks.append(int(row[3]))
    item.update(peak_kib=max(peaks), wall_s=part["seconds"])
    return trace, cuts, item


def main():
    case, replica, *parents = sys.argv[1:]
    trial = int(replica)
    sequence = order(case, trial)
    side, ranks, workers = CASES[case]
    serial = ranks == 1
    nodes = min(2, ranks)
    require(side == 16 and ranks*workers == (1 if serial else 16), "core budget")
    require((ranks, workers, nodes) == tuple(int(os.environ["SLURM_"+key]) for key in
            ("NTASKS", "CPUS_PER_TASK", "JOB_NUM_NODES")), "Slurm layout")
    job = int(os.environ["SLURM_JOB_ID"])
    base = Path.cwd()
    out = base/f"scale-{job}"
    out.mkdir()
    report = dict(job=job, case=case, trial=trial, source=(base/"revision").read_text().strip(),
                  binary=sha(base/"driver"), runner=sha(Path(__file__)), inputs=sha(base/"scale.sha256"),
                  affinity=sha(base/"affinity.py"), toolchain=(base/"toolchain").read_text().splitlines(),
                  runs={})
    require(report["source"] == SUPPORT_SOURCE, "unexpected solver")
    require(len(parents) == int(not serial), "unexpected parents")
    if not serial:
        folder = Path(parents[0])
        parent = json.loads((folder/"run.json").read_bytes())
        baseline = parent["runs"]["serial"]
        require(parent["case"] == "s16" and parent["trial"] == 0 and
                folder.name == f"scale-{parent['job']}" and
                all(parent[k] == report[k] for k in ("source", "runner", "binary", "affinity",
                    "toolchain", "inputs")) and sha(folder/"serial") == baseline["checkpoint"],
                "serial reference")
        expected = measure("s16", 0, "serial", baseline)[0]
        report["serial"] = parent["job"]

    hosts, results = {}, {}
    for tag in sequence:
        args = ["srun", "--exact", "--mpi=pmix_v4", "--cpu-bind=cores", "--kill-on-bad-exit=1",
                f"--cpus-per-task={workers}", f"--nodes={nodes}", f"--ntasks={ranks}",
                f"--ntasks-per-node={ranks//nodes}", f"--error={tag}-%t.log", f"--output={tag}-%t.txt",
                sys.executable, "-B", str(base/"affinity.py"), str(base/"driver"),
                "serial" if serial else str(workers), "--scaling"]
        if not serial:
            args += ["--peers", "--sync-rows", "--compact-lloyd", "--owner-proofs",
                     "--local-lloyd", "--local-sweeps"]
            if tag == "incident":
                args.append("--incident-supports")
        args += ["wave", "switch", "new", "end", tag, "forced" if serial else "assembly", "16"]
        seconds, samples = checked_run(args, out, ranks*workers)
        part = dict(allocation=samples, ranks=ranks, threads=workers, policy="forced" if serial else "assembly",
                    checkpoint=sha(out/tag), seconds=seconds,
                    reports=[capture(out, tag, i, hosts) for i in range(ranks)])
        results[tag] = measure(case, trial, tag, part)
        if not serial:
            require(results[tag][0] == expected, "different serial trace")
            require((folder/"serial").read_bytes() == (out/tag).read_bytes(), "native image")
        report["runs"][tag] = part
        print(tag, seconds, part["checkpoint"], flush=True)
    compare(case, results, order=sequence)
    (out/"run.json").write_text(json.dumps(report, allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
