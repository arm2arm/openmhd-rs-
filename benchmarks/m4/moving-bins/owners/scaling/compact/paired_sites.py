"""Audit local-coordinate clips and their independently rebuilt moving endpoints."""
import json
from pathlib import Path
import re
import sys

from sweep import INDEX, METRICS, STAGES, check_stage, require, sha

STATIC = "ca825ab3504672d3fee275ea230fb8a8f47beb46"
MOVING = "ac69f926825297c6c18783ce79685b8386558834"
FIELDS = ("cells", "resident", "total", "faces", "imported", "supports",
          "received", "ns", "control", "control_ns")
PATCH = ("cells", "faces", "total", "supports", "imported", "body", "peer",
         "received", "control", "ns", "control_ns")
COMMON = ((4, 2, 1), (4, 4, 2), (8, 1, 1), (8, 2, 1), (8, 4, 1), (8, 4, 2),
          (8, 8, 1), (16, 8, 1))
REANA = {"static": COMMON + ((2, 1, 1), (16, 4, 2), (32, 4, 2), (32, 8, 1)),
         "moving": COMMON + ((2, 4, 1), (16, 4, 1))}
SLURM = {"static": ((4, 2, 1), (8, 4, 1), (8, 4, 2), (16, 8, 1)),
         "moving": ((4, 2, 1), (8, 4, 1), (8, 4, 2), (16, 8, 1))}


def integers(values):
    require(all(type(v) is int and v >= 0 for v in values), "unsigned count")


def discovery(row, n, p):
    local, remote = row["cells"], row["resident"] - row["cells"]
    # One directory announcement per producer on this jittered initial grid.
    # Count both peer size exchanges separately from the cell summaries.
    size = 185*(p-1) + 4*(n-local) + 8*(p-1) + 56*remote
    peers, rest = divmod(row["received"]-row["control"]-size, 120)
    require(not rest and int(remote > 0) <= peers <= min(remote, p-1), "discovery framing")


def check_inventory(rows, n, p):
    require(len(rows) == p and len({r["total"] for r in rows}) == 1, "rank or face count")
    require(sum(r["cells"] for r in rows) == n, "ownership")
    total = rows[0]["total"]
    require(total <= sum(r["faces"] for r in rows) <= 2*total, "face coverage")
    for row in rows:
        integers(row.values())
        require(row["cells"] in (n//p, -(-n//p)) and 0 < row["faces"] <= total
                and row["supports"] >= 9*row["faces"] and row["ns"] and row["control_ns"],
                "geometry or time")
        require(row["cells"]+row["imported"] <= row["resident"] <= n and
                bool(row["imported"]) == (p > 1), "resident neighbours")
        discovery(row, n, p)


def parse_rank(lines, rank, shape):
    side, p, w = shape
    n = side**3
    require(len(lines) == 6, "missing rank lines")
    start, rates, end, euler, heun, patch = (line.split() for line in lines)
    require(patch[:5] == ["PATCH", "irregular", str(side), str(w), str(rank)], "patch identity")
    row = dict(zip(PATCH, map(int, patch[5:]), strict=True))
    for label, fields in (("start", start), ("end", end)):
        require(len(fields) == 5 and fields[:3] == ["RESIDENT", label, str(rank)], "endpoint")
        sites, imports = map(int, fields[3:])
        require(0 <= imports <= sites-row["cells"] and sites <= n, "endpoint site count")
        row[label] = sites
        row[label+"_imports"] = imports
    require(row["imported"] == row["start_imports"], "initial imports")
    row["resident"] = row["start"]
    # Recover the receive count without the directory from the exact
    # sealed owner and peer ledgers. The complete-geometry control uses
    # a different protocol in the motion example.
    row["full"] = row["control"]
    row["control"] = 233*(n-row["cells"]) + 8*(p-1)*((n+511)//512) + row["peer"]
    require(row["body"] == 216*n and row["peer"] >= 16*row["imported"], "certificate ledger")
    require(len(rates) == 10 and rates[:2] == ["RATES", str(rank)], "rate identity")
    imports, validation, payload, faces, cells = map(int, rates[2:7])
    require(imports == row["imported"] and validation == 32*(p-1) and payload == 72*imports
            and faces == row["faces"] and cells == row["cells"], "velocity halo")
    residuals = tuple(map(float, rates[7:]))
    require(all(0 <= v <= 2e-12 for v in residuals), "motion rate or boost error")
    row["rank"] = rank
    stages = {}
    for stage, values in zip(STAGES, (euler, heun), strict=True):
        require(values[:2] == ["SWEEP", stage], "stage order")
        index = 2+len(INDEX)
        sweep = dict(zip(INDEX, map(int, values[2:index]), strict=True))
        sweep.update(zip(METRICS, map(float, values[index:-1]), strict=True))
        stages[stage] = dict(sweep, digest=values[-1])
    require(all(stages["euler"][k] == stages["heun"][k] for k in INDEX[:-1]), "changed inventory")
    return row, stages, residuals


def verify(record):
    mode, shape = record["mode"], tuple(record["shape"])
    side, p, _ = shape
    n = side**3
    ranks = record["ranks"]
    require(mode in REANA and len(ranks) == p, "rank inventory")
    result = {}
    if mode == "static":
        rows = [dict(zip(FIELDS, r, strict=True)) for r in ranks]
    else:
        rows, stages, errors = zip(*(parse_rank(r, i, shape) for i, r in enumerate(ranks)),
                                    strict=True)
        for stage in STAGES:
            result[stage] = check_stage([s[stage] for s in stages], rows, n, False)
        result["end"] = max(r["end"] for r in rows)
        result["motion"] = max(max(r) for r in errors)
    check_inventory(rows, n, p)
    result.update(sites=max(r["resident"] for r in rows), faces=rows[0]["total"],
                  contacts=sum(r["supports"] for r in rows),
                  received=sum(r["received"] for r in rows),
                  control=sum(r["control"] for r in rows))
    return rows, result


def summarize(records, platform):
    expected = REANA if platform == "REANA" else SLURM
    require(platform in ("REANA", "Slurm"), "platform")
    matrix, builds, jobs, totals, repeated, layouts, stages = {}, {}, set(), {}, {}, {}, {}
    for record in records:
        mode = record["mode"]
        shape = tuple(record["shape"])
        require(mode in expected and shape in expected[mode], "layout")
        side, p, w = shape
        key = f"{mode} {side} {p} {w}"
        require(key not in matrix and record["job"] not in jobs, "duplicate case or job")
        jobs.add(record["job"])
        require(record["source"] == (STATIC if platform == "REANA" and mode == "static"
                                     else MOVING), "unexpected source")
        build = (record["binary"], record["runner"])
        require(all(re.fullmatch("[0-9a-f]{64}", s) for s in build)
                and builds.setdefault(mode, build) == build, "build provenance")
        if platform == "Slurm":
            binding = record["binding"]
            require(len(binding) == p and all(r[0] == 2*i//p and len(r[1]) == w
                    for i, r in enumerate(binding))
                    and len({(host, c) for host, cpus in binding for c in cpus}) == p*w, "binding")
        rows, result = verify(record)
        require(totals.setdefault(side, result["faces"]) == result["faces"], "global count")
        stable = [[r[k] for k in FIELDS if not k.endswith("ns")] for r in rows]
        require(layouts.setdefault((side, p), stable) == stable, "static or hybrid inventory")
        if mode == "moving":
            for stage in STAGES:
                ledger = result[stage]
                require(stages.setdefault((side, stage), ledger) == ledger, "ledger disagreement")
        require(repeated.setdefault((mode, side, p), result) == result, "worker dependence")
        matrix[key] = result
    require(len(matrix) == sum(map(len, expected.values())), "incomplete comparison")
    return matrix


def slurm(folder, mode, side, ranks, workers, job):
    rows, binding, nodes = [], [], {}
    for rank in range(ranks):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        binding.append([nodes.setdefault(info["node"], len(nodes)), info["cpus"]])
        lines = stem.with_suffix(".txt").read_text().splitlines()
        if mode == "static":
            parts, = [v.split() for v in lines if v.startswith("CLIPS ")]
            require(parts[:5] == ["CLIPS", "irregular", str(side), str(workers), str(rank)],
                    "clip rank")
            rows.append(list(map(int, parts[5:])))
        else:
            rows.append([v for v in lines if v.startswith(("RESIDENT ", "RATES ", "SWEEP ", "PATCH "))])
    record = dict(mode=mode, shape=[side, ranks, workers], job=job, binding=binding,
                  binary=sha(Path("clip" if mode == "static" else "driver")),
                  runner=sha(Path("paired_sites.sh")), source=Path("revision").read_text().strip(),
                  ranks=rows)
    require(record["source"] == MOVING and (side, ranks, workers) in SLURM[mode], "source or case")
    print(verify(record)[1])
    (folder/"record.json").write_text(json.dumps(record, allow_nan=False)+"\n")


if __name__ == "__main__":
    slurm(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
