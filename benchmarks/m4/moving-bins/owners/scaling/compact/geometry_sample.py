"""Audit one fresh process per rank in each Lloyd geometry measurement."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median

SOURCE = "0f11c9bae6765caad60c37930f25e2a74c43ea93"
MODES = ("compact", "local")
FIELDS = ("owned", "cells", "faces", "total", "imported", "body", "peer", "bytes", "ns", "kib")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path, side, ranks, mode, nodes):
    reports = []
    for rank in range(ranks):
        stem = path/(mode+"-"+str(rank))
        log = stem.with_suffix(".log").read_text().splitlines()
        binding, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        line, = [v for v in stem.with_suffix(".txt").read_text().splitlines()
                 if v.startswith("GEOMETRY ")]
        parts = line.split()
        require(parts[:4] == ["GEOMETRY", mode, str(side), str(rank)], "rank identity")
        values = dict(zip(FIELDS, map(int, parts[4:-1]), strict=True))
        values.update(digest=parts[-1], cpus=binding["cpus"],
                      node=nodes.setdefault(binding["node"], len(nodes)))
        reports.append(values)
    return reports


def check(side, ranks, mode, rows):
    n = side**3
    require(len(rows) == ranks and all(set(r) == set(FIELDS) | {"digest", "cpus", "node"}
            for r in rows), "incomplete measurement")
    require(all(type(r[k]) is int and r[k] >= 0 for r in rows for k in FIELDS), "negative count")
    require(all(len(r["cpus"]) == 1 and r["ns"] > 0 and r["kib"] > 0
                and r["owned"]*ranks == n for r in rows), "placement, time, memory or ownership")
    require(len({(r["node"], r["cpus"][0]) for r in rows}) == ranks and
            [r["node"] for r in rows] == [i*min(ranks, 2)//ranks for i in range(ranks)],
            "overlapping or unexpected binding")
    total, = {r["total"] for r in rows}
    digest, = {r["digest"] for r in rows}
    body, = {r["body"] for r in rows}
    require(total > 0 and body > 0 and re.fullmatch("[a-f0-9]{64}", digest), "geometry")
    if mode == "local":
        require(body == n*216 and all(r["cells"] == r["owned"]
                and 0 < r["faces"] <= total and r["imported"] <= n-r["owned"]
                and r["peer"] >= r["imported"]*16 for r in rows), "local residency")
        require(total <= sum(r["faces"] for r in rows) <= 2*total, "face incidence")
        if ranks > 1:
            require(all(r["faces"] < total and r["imported"] > 0 for r in rows), "local boundary")
    else:
        require(all(r["cells"] == n and r["faces"] == total and
                    r["peer"] == r["imported"] == 0 for r in rows), "replicated residency")
    traffic = sum(r["bytes"] for r in rows)
    # One length-prefixed ordered vector from each producer for each tile.
    headers = 17*n + 8*ranks*((n+511)//512)
    require(traffic == (body + headers)*(ranks-1) + sum(r["peer"] for r in rows),
            "message byte accounting")
    return digest, total, traffic


def verify(record):
    side, ranks = record["side"], record["ranks"]
    history = record["pairs"]
    require(record["source"] == SOURCE and side in (8, 16) and ranks in (1, 2, 4, 8)
            and len(history) == 3, "campaign")
    identity, placements, counts = set(), set(), {}
    for i, pair in enumerate(history):
        require(tuple(pair) == (MODES if i != 1 else MODES[::-1]), "launch order")
        for mode, rows in pair.items():
            digest, total, traffic = check(side, ranks, mode, rows)
            identity.add((digest, total))
            placements.add(tuple((r["node"], tuple(r["cpus"])) for r in rows))
            fixed = [{k: v for k, v in r.items() if k not in ("ns", "kib")} for r in rows]
            require(counts.setdefault(mode, fixed) == fixed, "changed geometry or traffic")
    require(len(identity) == len(placements) == 1, "different geometry or binding")
    return {mode: dict(
        seconds=median(max(r["ns"] for r in p[mode]) for p in history)/1e9,
        peak_kib=max(r["kib"] for p in history for r in p[mode]),
        bytes=sum(r["bytes"] for r in counts[mode]),
        max_cells=max(r["cells"] for r in counts[mode]),
        max_faces=max(r["faces"] for r in counts[mode]),
        max_imported=max(r["imported"] for r in counts[mode]))
        for mode in MODES}


def summarize(records):
    require(sorted((r["side"], r["ranks"]) for r in records) ==
            [(n, p) for n in (8, 16) for p in (1, 2, 4, 8)], "incomplete matrix")
    require(len({r["job"] for r in records}) == 8 and
            len({(r["binary"], r["verifier"]) for r in records}) == 1, "different builds")
    result, known = {}, {}
    for r in records:
        n, p = r["side"], r["ranks"]
        result[f"{n}-{p}"] = verify(r)
        first = r["pairs"][0]["compact"][0]
        key = first["digest"], first["total"]
        require(known.setdefault(n, key) == key, "changed geometry across layouts")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("side", type=int)
    cli.add_argument("ranks", type=int)
    cli.add_argument("job", type=int)
    a = cli.parse_args()
    nodes = {}
    trial = dict(source=Path("revision").read_text().strip(), job=a.job, side=a.side, ranks=a.ranks,
                 binary=sha(Path("driver")), verifier=sha(Path(__file__)), pairs=[])
    for j in range(3):
        pair = {mode: read(a.folder/str(j), a.side, a.ranks, mode, nodes)
                for mode in (MODES if j != 1 else MODES[::-1])}
        trial["pairs"].append(pair)
    print(verify(trial))
    (a.folder/"record.json").write_text(json.dumps(trial, allow_nan=False)+"\n")
