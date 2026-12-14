"""Audit the local quadratic fits against serial and paired complete-fit controls."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from fit_run import CASES, SOURCE, census, fitted, order
from replay_scaling import ROOT, divergence, pack as scale_pack, placement, read
from replay_scaling import reference, segment, stats, summarize, trial
from run import require, sha
from halo.verify import halos

DEFAULT = ROOT / "tests/reference/m3_moving_owners" / SOURCE[:10]


def pack(folder):
    run = scale_pack(folder)
    for tag, part in run["runs"].items():
        for rank, record in enumerate(part["reports"]):
            raw = (folder/f"{tag}-{rank}.log").read_text().splitlines()
            record["FITS"] = [s for s in raw if s.startswith("FITS ")]
    return run


def receipt(run):
    key = run["case"]
    require(run["source"] == SOURCE and run["runner"] == sha(HERE/"fit_run.py") and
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


def fit_counts(part, tag, n):
    counts = []
    entries = []
    offset = 2 if tag == "restart" else 0
    for rank, row in enumerate(part["reports"]):
        sizes = census(row["FITS"], rank, tag, n)
        local = []
        for k, (size, phase, matrix) in enumerate(zip(sizes, row["phase"], row["matrix"], strict=True), 1):
            values = matrix.split()
            restricted = int((offset+k) % 4 != 0)
            require(values[:4] == ["MATRIX", str(rank), str(k), str(restricted)] and len(values) == 7
                    and all(0 < int(x) <= n*n for x in values[4:6]), "matrix stage")
            local.append(tuple(map(int, values[4:6])))
            fields = phase.split()
            require(int(fields[5]) == int(fields[6]) and
                    0 <= int(fields[5]) <= size and 0 <= int(values[6]) <= size, "fit coverage")
        entries.append(local)
        counts.append([x for k, x in enumerate(sizes, offset+1) if k % 4])
    for k, step in enumerate(zip(*entries, strict=True), offset+1):
        rows, columns = map(sum, zip(*step, strict=True))
        require(rows == columns and (k % 4 or len(set(step)) == 1), "transpose mismatch")
    for step in zip(*counts, strict=True):
        require(sum(step) >= n, "insufficient global support")
    return counts


def same_work(reference_part, candidate):
    for rank, (a, b) in enumerate(zip(reference_part["reports"], candidate["reports"], strict=True)):
        for name in ("trace", "matrix", "predict", "field", "screen", "DIVB"):
            require(a[name] == b[name], f"changed {name}")
        require(halos(a, rank) == halos(b, rank), "changed halo size")
        first, second = stats(a, rank), stats(b, rank)
        for name in first:
            if name == "COST":
                require(first[name][0][2:] == second[name][0][2:], "changed work or payload")
            else:
                require(first[name] == second[name], f"changed {name} work")
        for name, end in (("clip", 8), ("window", 9), ("phase", 7)):
            for left, right in zip(a[name], b[name], strict=True):
                require(left.split()[:end] == right.split()[:end], "changed geometry tasks")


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
            require(not part["reports"][0]["FITS"], "MPI fits in serial")
        else:
            if key not in ("prefix", "restart"):
                same_work(next(iter(run["runs"].values())), part)
            sizes = fit_counts(part, tag, n)
            require(counts.setdefault(fitted(tag), sizes) == sizes, "unstable fit counts")
            row["fits"] = sum(map(sum, sizes))
            row["peak_fits"] = max(map(max, sizes))
        result[tag] = row
    if ranks == 1:
        return result
    groups = {}
    for sparse in sorted(counts):
        cases = [v for tag, v in result.items() if fitted(tag) == sparse]
        samples = [v["advance"] for v in cases]
        require(all(all(v[k] == cases[0][k] for k in ("cuts", "payload", "fits", "peak_fits"))
                    for v in cases), "different fit policy or traffic")
        groups["fits" if sparse else "window"] = dict(
            seconds=median(v["seconds"] for v in cases), advance=median(samples),
            geometry=median(v["geometry"] for v in cases), peak_kib=max(v["peak_kib"] for v in cases),
            advance_range=[min(samples), max(samples)], trials=len(samples),
            **{name: cases[0][name] for name in ("cuts", "payload", "fits", "peak_fits")})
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
    require(results["irregular"]["fits"]["cuts"] == results["restart"]["fits"]["cuts"],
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
        expected = [sha256(f"FITS {rank} modes field row column retry\n".encode()).hexdigest()
                    for rank in range(4)]
        require(controls[route] == expected, "damaged fault proof")
    for key in ("relay", "s8", "gas"):
        require(parents[key] == parents["direct"], "inconsistent build dependencies")
    schedule = dict(small=["s8", "direct", "relay"], s16=["small"],
                    irregular=["gas", "direct", "relay"], prefix=["gas", "direct", "relay"],
                    restart=["prefix"], r16=["s16"], r8=["s16"], r2=["r16"], r4=["r8"])
    for key, dependencies in schedule.items():
        require(parents[key] == [jobs[v] for v in dependencies], "missing dependency")
    return jobs


def validate_native(data, info):
    images = data/"images.json"
    require(sha(images) == info["images"]["sha256"], "modified comparison across builds")
    pairs = json.loads(images.read_bytes())
    require(len(pairs) == 6 and
            len({pairs[str(info["jobs"][case])]["source_id"] for case in ("s8", "s16", "gas")}) == 1,
            "inconsistent native images")
    for case, old, revision in (("s8", "2314", "92d54e5f1a"), ("s16", "2315", "92d54e5f1a"),
                                ("gas", "2296", "22959bc2a3")):
        previous = json.loads((DEFAULT.parent/revision/"images.json").read_bytes())[old]
        new = pairs[str(info["jobs"][case])]
        require(pairs[old] == previous and previous["source_id"] != new["source_id"]
                and all(previous["serial"][k] == new["serial"][k] for k in ("sha256", "compared_bytes")),
                "different native state")
        job = read(data/f"{info['jobs'][case]}.json.gz")
        require(job["case"] == case and job["runs"]["serial"]["checkpoint"] == new["serial"]["file"],
                "different endpoint digest")


def checked(data):
    info = json.loads((data/"checks.json").read_bytes())
    require(info["source"] == SOURCE and
            {p.name: sha(p) for p in sorted(data.glob("*.json.gz"))} == info["hashes"], "archive hashes")
    require(evidence(info["schedule"], info["controls"]) == info["jobs"], "changed schedule")
    require(info["schedule"][0].split()[2:] == [str(info["workspace"]["job"]), str(info["build"]["job"])],
            "build dependencies")
    for name, value in info["tools"].items():
        require(sha(ROOT/name) == value, f"changed analysis source {name}")
    jobs = [read(data/f) for f in info["hashes"]]
    require(all(run["binary"] == info["binary"] and run["toolchain"] == info["toolchain"]
                and info["jobs"][run["case"]] == run["job"] for run in jobs), "mixed receipts")
    validate_native(data, info)
    values = verify(jobs)
    require(values == info["results"], "different timing reduction")
    return values


def collect(folder, output):
    jobs = []
    controls = {}
    lines = (folder/"fits.jobs").read_text().splitlines()
    for line in lines:
        job, case, *_ = line.split()
        require(job.isdecimal() and f"COMPLETE {job}" in
                (folder/f"fit-{job}.log").read_text().splitlines(), "incomplete job")
        if case in CONTROL_CASES:
            controls[case] = [sha(folder/f"fault-{job}-{rank}.txt") for rank in range(4)]
            continue
        path = folder/f"fit-{job}"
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
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("--collect", type=Path, help="directory containing a complete new Slurm run")
    args = parser.parse_args()
    values = checked(args.data) if args.collect is None else collect(args.collect, args.data)
    print(json.dumps(values, indent=2, allow_nan=False))
