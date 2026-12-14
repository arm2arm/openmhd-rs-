"""Audit owner and producer fit counts against the serial and quadratic-only controls."""
import argparse
import gzip
from hashlib import sha256
import json
import re
from pathlib import Path
from statistics import median

from linear_run import CASES, HERE, SOURCE, counts, local, order, require, sha
from replay_fits import fit_counts, pack as pack_fits, same_work
from replay_scaling import ROOT, divergence, placement, read, reference, segment, summarize, trial

RUNNER = "48cca4bfa9e3193ebf52078d9d40f23a3e0e7892"
DEFAULT = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]


def pack(folder):
    run = pack_fits(folder)
    for tag, part in run["runs"].items():
        for rank, record in enumerate(part["reports"]):
            raw = (folder/f"{tag}-{rank}.log").read_text().splitlines()
            record["LINEAR"] = [s for s in raw if s.startswith("LINEAR ")]
    return run


def receipt(run):
    key = run["case"]
    require(run["source"] == SOURCE and run["runner"] == sha(HERE/"linear_run.py") and
            run["affinity"] == sha(ROOT/"benchmarks/cosmology/planar-gas/slurm/affinity.py"),
            "wrong solver or runner")
    require(list(run["runs"]) == order(key), "missing or reordered trial")
    side, ranks, workers = CASES[key]
    require(side == run["side"], "resolution")
    assigned = placement(run)
    serial = ranks == 1
    for part in run["runs"].values():
        require(len(part["reports"]) == part["ranks"] == ranks and part["threads"] == workers and
                part["policy"] == ("forced" if serial else "assembly") and
                part["clipped"] is (not serial) and part["opening"] is (not serial), "rank setup")
        used = set()
        for row in part["reports"]:
            pins = {(row["node"], cpu) for cpu in row["cpus"]}
            require(len(pins) == len(row["cpus"]) == workers and not used & pins,
                    "overlapping rank cores")
            used.update(pins)
        require(used == assigned and len({node for node, cpu in used}) == (1 if serial else 2),
                "Slurm placement")


def support(part, tag, n):
    # Both modes retain the earlier quadratic compression.
    q = fit_counts(part, tag if tag in ("prefix", "restart") else "fits", n)
    selected = []
    for rank, report in enumerate(part["reports"]):
        lines = report["FITS"] + report["LINEAR"] + report["phase"] + report["matrix"]
        selected.append(counts(lines, rank, tag, n))
    for step in zip(*selected, strict=True):
        require(sum(step) >= n, "incomplete global fit coverage")
    return q, selected


def metrics(run, serial):
    key = run["case"]
    side, ranks, workers = CASES[key]
    n = side**3
    is_wave = side != 4
    if ranks > 1:
        require(run["serial"] == serial["job"], "wrong serial comparison")
    ref = serial["runs"]["serial"]
    args = reference(ref, "wave" if is_wave else "irregular", n)
    if is_wave:
        expected = divergence(ref["reports"][0], 0, n)
    result = {}
    counts = {}
    for tag, part in run["runs"].items():
        if is_wave:
            v = trial(part, tag, (side, ranks, workers), placement(run), args, expected)
            times = v["maxima"]
            row = dict(seconds=v["wall_seconds"], advance=times["advance"]/1e9,
                       geometry=times["geometry"]/1e9, peak_kib=times["peak_kib"],
                       payload=v["advance_bytes"], cuts=v["cuts"], cpu=v["cpu"])
        elif ranks == 1:
            v = segment(part, tag, "forced", *args)
            row = dict(seconds=v["seconds"], advance=v["max_advance_seconds"], peak_kib=v["peak_kib"])
        else:
            v = summarize(part, tag, "irregular", *args)
            row = dict(seconds=v["seconds"], advance=v["advance_seconds"], geometry=v["geometry_seconds"],
                       peak_kib=v["peak_kib"], payload=v["advance_bytes"], cuts=v["cuts"])
        if ranks == 1:
            require(not part["reports"][0]["FITS"] and not part["reports"][0]["LINEAR"], "MPI fits in serial")
        else:
            if key not in ("prefix", "restart"):
                same_work(next(iter(run["runs"].values())), part)
            q, sizes = support(part, tag, n)
            require(counts.setdefault(local(tag), sizes) == sizes, "unstable fit counts")
            first = next(iter(run["runs"].values()))
            require([v["FITS"] for v in part["reports"]] == [v["FITS"] for v in first["reports"]],
                    "changed quadratic work")
            row["quadratic"] = sum(map(sum, q))
            row["fits"] = sum(map(sum, sizes))
            row["peak_fits"] = max(map(max, sizes))
        result[tag] = row
    if ranks == 1:
        return result
    groups = {}
    for sparse in sorted(counts):
        cases = [v for tag, v in result.items() if local(tag) == sparse]
        samples = [v["advance"] for v in cases]
        require(all(all(v[k] == cases[0][k] for k in ("cuts", "payload", "quadratic", "fits", "peak_fits"))
                    for v in cases), "different fit policy or traffic")
        groups["linear" if sparse else "fits"] = dict(
            seconds=median(v["seconds"] for v in cases), advance=median(samples),
            geometry=median(v["geometry"] for v in cases), peak_kib=max(v["peak_kib"] for v in cases),
            advance_range=[min(samples), max(samples)], trials=len(samples),
            **{name: cases[0][name] for name in ("cuts", "payload", "quadratic", "fits", "peak_fits")})
    if is_wave:
        require(len({v["cpu"] for v in result.values()}) == 1, "CPU model changed")
    return groups


def verify(jobs):
    runs = {run["case"]: run for run in jobs}
    require(runs.keys() == CASES.keys() and len(jobs) == len(runs) == len({r["job"] for r in jobs}),
            "duplicate or missing fit comparison")
    require(len({(r["binary"], tuple(r["toolchain"])) for r in jobs}) == 1, "mixed builds")
    require(runs["restart"]["prefix"] == runs["prefix"]["job"], "restart source")
    for run in jobs:
        receipt(run)
    results = {}
    for case, (side, _, _) in CASES.items():
        serial = runs["gas" if side == 4 else f"s{side}"]
        results[case] = metrics(runs[case], serial)
    require(results["irregular"]["linear"]["cuts"] == results["restart"]["linear"]["cuts"],
            "different placement after restart")
    return results


CONTROL_CASES = {"direct", "relay"}


def evidence(lines, controls):
    """Check that the two failure controls gated every distributed comparison."""
    jobs, parents = {}, {}
    for line in lines:
        job, key, *after = line.split()
        require(key not in jobs and int(job) not in jobs.values(), "repeated job")
        jobs[key] = int(job)
        parents[key] = list(map(int, after))
    require(jobs.keys() == CASES.keys() | CONTROL_CASES and controls.keys() == CONTROL_CASES,
            "missing job or fault control")
    for route in CONTROL_CASES:
        expected = [sha256(f"LINEAR {rank} modes field row column retry\n".encode()).hexdigest()
                    for rank in range(4)]
        require(controls[route] == expected, "damaged fault proof")
    for key in ("relay", "s8", "gas"):
        require(parents[key] == parents["direct"], "inconsistent build dependencies")
    schedule = dict(small=["s8", "direct", "relay"], s16=["small", "irregular", "restart"],
                    irregular=["gas", "direct", "relay"], prefix=["gas", "direct", "relay"],
                    restart=["prefix"], r16=["s16"], r8=["s16"], r2=["r16"], r4=["r8"])
    for key, dependencies in schedule.items():
        require(parents[key] == [jobs[v] for v in dependencies], "missing dependency")
    return jobs


def tool_hashes():
    prior = ROOT/"tests/reference/m3_moving_owners/0b1a472c02/checks.json"
    tools = json.loads(prior.read_bytes())["tools"]
    for path in ("PLAN.md", "linear.sh", "linear_run.py", "submit_linear.py",
                 "replay_linear.py", "test_linear.py", "plot_linear.py"):
        tools[str((HERE/path).relative_to(ROOT))] = sha(HERE/path)
    return tools


def archive(folder, output, workspace, lines, controls, results):
    """Seal the sanitized traces together with the two successful build receipts."""
    tools = tool_hashes()
    receipts = json.loads(workspace.read_bytes())
    jobs = evidence(lines, controls)
    workspace_job, build = lines[0].split()[2:]
    require(workspace_job == str(receipts["job"]) and receipts["source"] == SOURCE and
            receipts["archive"] == sha(folder/"source.tar.gz") and receipts["kind"] == "suite",
            "different workspace source")
    require(f"COMPLETE {build}" in (folder/f"build-{build}.log").read_text().splitlines() and
            "Finished " in (folder/"mpi-lint.log").read_text(), "build incomplete")
    require((folder/"revision").read_text().strip() == SOURCE and
            sha(folder/"affinity.py") == tools["benchmarks/cosmology/planar-gas/slurm/affinity.py"],
            "different launch source")
    runners = {"run.py": HERE.parent, "fit_run.py": HERE.parent/"fits",
               **dict.fromkeys(("linear.sh", "submit_linear.py", "linear_run.py"), HERE)}
    sealed = {name: h for h, name in (line.split() for line in (folder/"linear.sha256").read_text().splitlines())}
    require(sealed.keys() == runners.keys() and
            all(sha(folder/f) == sha(path/f) == sealed[f] for f, path in runners.items()),
            "runner mismatch")
    binaries = {name: h for h, name in (line.split() for line in (folder/"binary.sha256").read_text().splitlines())}
    require(binaries == {name: sha(folder/name) for name in ("driver", "faults")}, "binary mismatch")

    def passed(name):
        text = (folder/name).read_text()
        require("FAILED" not in text, "failed release tests")
        return sum(map(int, re.findall(r"test result: ok\. (\d+) passed", text)))

    logs = ("mpi-tests.log", "library.log", "mesh.log", "mpi-lint.log")
    build_info = dict(job=int(build), source_archive=receipts["archive"],
                      mpi_passed=passed(logs[0]), lib_passed=passed(logs[1]), mesh_passed=passed(logs[2]),
                      logs={name: sha(folder/name) for name in logs})
    info = dict(source=SOURCE, runner_commit=RUNNER, schedule=lines, controls=controls, jobs=jobs,
                binary=binaries["driver"], fault_binary=binaries["faults"], tools=tools,
                workspace=receipts, build=build_info, results=results,
                toolchain=(folder/"toolchain").read_text().splitlines(),
                hashes={p.name: sha(p) for p in sorted(output.glob("*.json.gz"))})
    (output/"checks.json").write_text(json.dumps(info, indent=2, sort_keys=True, allow_nan=False)+"\n")
    checked(output)


def checked(data):
    info = json.loads((data/"checks.json").read_bytes())
    require(info["source"] == SOURCE and
            {p.name: sha(p) for p in sorted(data.glob("*.json.gz"))} == info["hashes"], "archive hashes")
    require(evidence(info["schedule"], info["controls"]) == info["jobs"], "changed schedule")
    require(info["schedule"][0].split()[2:] == [str(info["workspace"]["job"]), str(info["build"]["job"])],
            "build dependencies")
    suite, build = info["workspace"], info["build"]
    require(suite["source"] == SOURCE and suite["archive"] == build["source_archive"] and
            (suite["passed"], suite["ignored"]) == (943, 10) and
            (build["mpi_passed"], build["lib_passed"], build["mesh_passed"]) == (27, 186, 2),
            "build evidence")
    require(info["runner_commit"] == RUNNER and info["tools"] == tool_hashes(), "missing source hashes")
    for name, value in info["tools"].items():
        require(sha(ROOT/name) == value, f"changed analysis source {name}")
    jobs = [read(data/f) for f in info["hashes"]]
    require(all(run["binary"] == info["binary"] and run["toolchain"] == info["toolchain"]
                and info["jobs"][run["case"]] == run["job"] for run in jobs), "mixed receipts")
    values = verify(jobs)
    require(values == info["results"], "different timing reduction")
    return values


def collect(folder, output, workspace=None):
    jobs = []
    controls = {}
    lines = (folder/"linear.jobs").read_text().splitlines()
    for line in lines:
        job, case, *_ = line.split()
        require(job.isdecimal() and f"COMPLETE {job}" in
                (folder/f"linear-{job}.log").read_text().splitlines(), "incomplete job")
        if case in CONTROL_CASES:
            controls[case] = [sha(folder/f"fault-{job}-{rank}.txt") for rank in range(4)]
            continue
        path = folder/f"linear-{job}"
        run = pack(path)
        require(int(job) == run["job"] and case == run["case"] and list(run["runs"]) == order(case),
                "job identity")
        require(run["binary"] == sha(folder/"driver"), "changed driver")
        for tag, part in run["runs"].items():
            require(sha(path/tag) == part["checkpoint"], "native file changed")
        jobs.append(run)
    evidence(lines, controls)
    results = verify(jobs)
    output.mkdir()
    for run in jobs:
        path = output/f"{run['job']}.json.gz"
        body = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
        path.write_bytes(gzip.compress(body, mtime=0))
    if workspace is not None:
        archive(folder, output, workspace, lines, controls, results)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("--collect", type=Path, help="directory containing a complete new Slurm run")
    parser.add_argument("--workspace", type=Path, help="include the workspace receipt for a sealed archive")
    args = parser.parse_args()
    if args.workspace and not args.collect:
        parser.error("--workspace requires --collect")
    values = checked(args.data) if args.collect is None else collect(args.collect, args.data, args.workspace)
    print(json.dumps(values, indent=2, allow_nan=False))
