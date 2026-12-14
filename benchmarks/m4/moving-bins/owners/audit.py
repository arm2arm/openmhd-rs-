"""Compact and verify the moving-owner Slurm traces with the standard library."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pack(folder):
    run = json.loads((folder / "run.json").read_bytes())
    # Replace hostnames by ordinals. Keep each rank's CPU mask to check for
    # overlapping allocations and retain the original scientific text.
    for tag, segment in run["segments"].items():
        ranks = []
        hosts = {}
        for rank in range(segment["ranks"]):
            stem = folder / f"{tag}-{rank}"
            lines = stem.with_suffix(".log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            host = hosts.setdefault(binding["node"], len(hosts))
            ranks.append(dict(node=host, cpus=binding["cpus"],
                              trace=stem.with_suffix(".txt").read_text(),
                              halo=[v for v in lines if v.startswith("openmhd-halo ")]))
        segment["reports"] = ranks
    return run


def trace(report, rank, count, resume):
    lines = [line.split() for line in report["trace"].splitlines()]
    steps = []
    if resume:
        first = lines.pop(0)
        require(len(first) == 7 and first[:2] == ["RESUME", str(rank)], "restart rank")
        steps.append(tuple(map(int, first[2:])))
    require(len(lines) == count, "missing or surplus tick")
    for number, line in enumerate(lines, 1):
        require(len(line) == 20 and line[:3] == ["TICK", str(rank), str(number)], "tick order")
        steps.append(tuple(map(int, line[3:8])))
    for cells, pending, sent, received, deferred in steps:
        require(0 <= pending <= cells and 0 <= deferred <= sent and 0 <= received <= cells,
                "invalid rank ledger counters")
    return steps, [line[8:] for line in lines]


def verify(run):
    problem = run["problem"]
    mode = run["mode"]
    require(problem in ("gas", "wave", "irregular") and mode in ("mixed", "deep"), "case")
    require(run["runner"] == hashlib.sha256(Path(__file__).with_name("run.py").read_bytes()).hexdigest(),
            "runner version")
    require(re.fullmatch("[0-9a-f]{40}", run["source"]) and
            re.fullmatch("[0-9a-f]{64}", run["binary"]), "source or driver identity")
    segments = run["segments"]
    require(set(segments) == {"serial", "prefix", "restart", "direct"}, "segments")
    small = segments["prefix"]["ranks"]
    large = segments["direct"]["ranks"]
    require(segments["serial"]["ranks"] == 1 and 2 <= small < large
            and segments["restart"]["ranks"] == large, "restart layout")
    n = 64 if problem == "irregular" else 512
    limit = 2 ** -19 if problem == "irregular" else 1 / 512
    events = 32 if mode == "deep" else 8
    serial, ticks = trace(segments["serial"]["reports"][0], 0, events, False)
    require(serial[1][1] > 0, "restart has no pending flux")
    for j, t in enumerate(ticks, 1):
        time, tick, total, closes, faces, solves, rho, p, gcl, budget, residual, digest = t
        require(float(time) == limit * j / events and int(total) == 1 << 20 and
                int(tick) * (events // 2) == ((j - 1) % (events // 2) + 1) * int(total),
                "incorrect physical time or dyadic clock")
        require(0 <= int(closes) <= n and int(faces) >= 0 and int(solves) > 0 and
                math.isfinite(float(rho)) and float(rho) > 0 and
                math.isfinite(float(p)) and float(p) > 0 and
                0 <= float(gcl) <= 1e-12 and 0 <= float(budget) <= 1e-10 and
                0 <= float(residual) <= 1e-9, "physical gate")
        require(serial[j - 1][0] == (0 if tick == total else n)
                and serial[j - 1][2:] == (0, 0, 0), "serial ledger extent")
        require(re.fullmatch("[a-f0-9]{64}", digest), "checkpoint hash")
    result = {}
    for tag in ("serial", "prefix", "restart", "direct"):
        segment = segments[tag]
        ranks = segment["ranks"]
        resume = tag == "restart"
        begin = 2 if resume else 0
        end = 2 if tag == "prefix" else events
        require(segment["checkpoint"] == ticks[end - 1][-1], "on-disk checkpoint")
        require(len(segment["reports"]) == ranks and segment["seconds"] > 0, "rank reports")
        rows = []
        pins = set()
        payload = full = 0
        for rank, report in enumerate(segment["reports"]):
            cpu, = report["cpus"]
            pins.add((report["node"], cpu))
            steps, scientific = trace(report, rank, end - begin, resume)
            require(scientific == ticks[begin:end], f"{tag} rank {rank} differs from serial")
            rows.append(steps)
            if tag == "serial":
                require(not report["halo"], "unexpected serial halo")
                continue
            line, = report["halo"]
            match = re.fullmatch(
                r"openmhd-halo rank=(\d+) stage=moving-ledger mode=sparse calls=(\d+) "
                r"payload_bytes=(\d+) full_bytes=(\d+) payload_seconds=([0-9.]+)", line)
            require(match is not None, "malformed halo report")
            owner, calls, received, replicated = map(int, match.groups()[:4])
            require(owner == rank and calls == (1 if tag == "prefix" else 2) and
                    received == 22 * 8 * sum(s[3] for s in steps), "sparse payload accounting")
            payload += received
            full += replicated
        require(len(pins) == ranks and
                len({node for node, _ in pins}) == min(2, ranks), "CPU overlap or node count")
        totals = []
        for j, stage in enumerate(zip(*rows)):
            values = [sum(col) for col in zip(*stage)]
            reference = serial[j + begin - int(resume)]
            require(tuple(values[:2]) == reference[:2] and values[2] == values[3]
                    and values[4] <= values[1], "missing, duplicated or unbalanced ledger rows")
            if values[0] and ranks > 1:
                require(max(s[0] for s in stage) < n, "replicated in-flight ledger")
            totals.append(values)
        sent = sum(s[2] for s in totals)
        pending = sum(s[4] for s in totals)
        if tag != "serial":
            calls = 1 if tag == "prefix" else 2
            require(full == calls * (ranks - 1) * n * 22 * 8, "wrong full broadcast estimate")
            require(payload == 22 * 8 * sent, "payload not equal to total sent")
        result[tag] = dict(sent=sent, sent_pending=pending, payload_bytes=payload, full_bytes=full,
                           max_cells=max(s[0] for row in rows for s in row))
    require(result["restart"] == result["direct"], "migration changed on resume")
    return dict(job=run["job"], case=f"{problem}-{mode}", ranks=[small, large], ticks=events,
                pending_at_restart=serial[1][1], min_density=min(float(t[6]) for t in ticks),
                min_pressure=min(float(t[7]) for t in ticks), max_gcl=max(float(t[8]) for t in ticks),
                max_budget=max(float(t[9]) for t in ticks), max_residual=max(float(t[10]) for t in ticks),
                final=ticks[-1][-1], direct=result["direct"], prefix=result["prefix"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--pack", type=Path, help="compact Slurm run directories here")
    args = parser.parse_args()
    if args.pack:
        args.pack.mkdir(parents=True, exist_ok=True)
    for path in args.paths:
        run = pack(path) if args.pack else json.loads(gzip.decompress(path.read_bytes()))
        result = verify(run)
        if args.pack:
            dest = args.pack / f'{run["job"]}.json.gz'
            raw = json.dumps(run, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
            dest.write_bytes(gzip.compress(raw, mtime=0))
        print(json.dumps(result, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
