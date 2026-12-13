"""Recompute the curve comparison from original REANA outputs, without MPI."""
import argparse
import csv
import io
import json
import re
import tarfile
import tempfile
from pathlib import Path

from mpi_case import require, scientific_checks, sha
from mpi_matrix import curve_cases, time_bin_cases


def unpack(body):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as archive:
        for entry in archive:
            require(entry.isfile() and entry.name not in files, "duplicate or non-file member")
            files[entry.name] = archive.extractfile(entry).read()
    return files


def read_case(files, key, spec, build):
    def get(name):
        return files[key + "/" + name]

    receipt = json.loads(get("result.json"))
    terminal = json.loads(get("terminal.json"))
    inputs = json.loads(get("inputs.json"))
    uid = receipt["uuid"]
    require(terminal["status"] == "finished" and terminal["workflow"] == receipt["workflow"]
            and uid == terminal["id"] == inputs["uuid"], key + " terminal identity")
    require(sha(get("inputs.json")) == receipt["inputs"]
            and sha(get("case.json")) == inputs["files"]["case.json"]["sha256"]
            and build["compressed"] == inputs["files"]["openmhd-mpi.gz"]["sha256"],
            key + " inputs")
    case = dict(spec, source=build["source"], binary_sha256=build["binary_sha256"],
                parent=build["uuid"])
    require(json.loads(get("case.json")) == case, key + " configuration")
    for name in ("result.json", "output.tar.gz", "process.log"):
        require(sha(get("outputs/" + name)) == receipt["outputs"][name]["sha256"], key + " output")
    row = json.loads(get("outputs/result.json"))
    body = get("outputs/output.tar.gz")
    log = get("outputs/process.log")
    require(row["case"] == case and sha(body) == row["archive_sha256"]
            and sha(log) == row["stdout_stderr_sha256"], key + " result")
    pattern = (r"^openmhd-mpi rank=(\d+) ranks=(\d+) threads=(\d+) work_items=(\d+) "
               r"halo_bytes_received=(\d+) .* curve=(\w+)$")
    reports = sorted(re.findall(pattern, log.decode(), re.MULTILINE), key=lambda r: int(r[0]))
    curve = "Morton" if case.get("curve", "morton") == "morton" else "PeanoHilbert"
    require(len(reports) == case["ranks"], key + " rank count")
    sample, = row["samples"]
    for i, report in enumerate(reports):
        rank = sample["ranks"][i]
        require(report == (str(i), str(case["ranks"]), str(case["threads"]),
                           str(rank["work"]), str(rank["halo"]), curve), key + " rank report")
    outputs = unpack(body)
    owners = outputs.pop("ownership.csv", b"")
    require(outputs and {k: sha(v) for k, v in outputs.items()} == row["scientific"],
            key + " scientific digests")
    with tempfile.TemporaryDirectory() as temp:
        for name, data in outputs.items():
            require(Path(name).name == name, "nonlocal scientific output")
            (Path(temp) / name).write_bytes(data)
        require(scientific_checks(case, Path(temp)) == row["diagnostics"], key + " diagnostics")
    rank_rows = sample["ranks"]
    summary = dict(workflow=receipt["workflow"], uuid=uid,
                   work=[r["work"] for r in rank_rows],
                   halo_bytes=[r["halo"] for r in rank_rows])
    return summary, outputs, list(csv.DictReader(io.StringIO(owners.decode())))


def geometry_checks(cases, ownership):
    maps = {}
    for key, spec in cases.items():
        if spec["reference"] or spec["family"] != "mesh":
            continue
        rows = ownership[key]
        n = 5 if spec["problem"] == "flip" else spec["n"] ** 3
        counts = [[0] * spec["ranks"] for _ in range(1 + len(spec["times"]))]
        owners = {}
        for row in rows:
            step, rank, work = map(int, (row["step"], row["owner"], row["clipping_predicates"]))
            require(0 <= rank < spec["ranks"] and work > 0 and 0 <= step < len(counts),
                    key + " clipping records")
            counts[step][rank] += work
            owners[step, row["id"]] = rank
        ids = {identity for _, identity in owners}
        require(len(ids) == n and len(owners) == len(rows) == len(counts)*n, key + " owner coverage")
        if spec.get("empty_owner"):
            require(len(set(owners.values())) == 1, key + " single owner")
        maps[key] = owners
    hilbert = maps["jitter-mesh-peano-hilbert"]
    require(hilbert == maps["jitter-mesh-reverse"], "jitter input order")
    morton = maps["jitter-mesh-morton"]
    require(hilbert.keys() == morton.keys() and hilbert != morton, "curve change")
    return dict(jitter_changed_cell_epochs=sum(hilbert[k] != morton[k] for k in hilbert),
                jitter_cell_epochs=len(hilbert))


def bin_checks(ownership):
    reference, result = {}, {}
    for curve in ("morton", "peano-hilbert"):
        rows = ownership["bin-weighted-" + curve]
        if curve == "peano-hilbert":
            require(rows == ownership["bin-reverse"], "time-bin input order")
        values = {row["id"]: tuple(int(row[k]) for k in ("bin", "cell_updates", "weight"))
                  for row in rows}
        require(len(values) == len(rows) == 64 and (not reference or values == reference),
                "per-cell work is curve independent")
        reference = values
        work = {k: [0]*4 for k in ("unit_owner", "owner")}
        for row in rows:
            depth, cells, weight = values[row["id"]]
            require(0 <= depth <= 3 and cells == 1 << depth and weight >= cells, "invalid work")
            for k, totals in work.items():
                rank = int(row[k])
                require(0 <= rank < len(totals), "time-bin owner")
                totals[rank] += weight
        result[curve] = work
    counts = [sum(b == i for b, _, _ in reference.values()) for i in range(4)]
    require(counts[3] == 8 and sum(counts[:3]) == 56, "mixed bins")
    return dict(cells_per_bin=counts, predicted_work=result)


def reduce_archive(path, bins):
    body = path.read_bytes()
    files = unpack(body)
    builds = json.loads(files["builds.json"])
    build = builds["mpi"]
    require(all(b["passed"] and b["source"] == build["source"]
                and all(c["status"] == 0 for c in b["commands"]) for b in builds.values()),
            "preflight")
    cases = time_bin_cases() if bins else curve_cases()
    require({k.split("/")[0] for k in files} == set(cases) | {"builds.json"}, "case set")
    summary, ownership, controls = {}, {}, {}
    for key, spec in cases.items():
        summary[key], outputs, ownership[key] = read_case(files, key, spec, build)
        if spec["reference"]:
            controls[spec["label"]] = outputs
        require(outputs == controls[spec["label"]], key + " serial bytes")
    require(len({s["uuid"] for s in summary.values()}) == len(cases), "distinct workflows")
    checks = bin_checks(ownership) if bins else geometry_checks(cases, ownership)
    return dict(archive_sha256=sha(body), source=build["source"], binary=build["binary_sha256"],
                matched=len(summary), controls=len(controls), checks=checks, cases=summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--bins", action="store_true")
    args = parser.parse_args()
    print(json.dumps(reduce_archive(args.archive, args.bins), indent=2, allow_nan=False))
