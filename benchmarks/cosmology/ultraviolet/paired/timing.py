"""Aggregate MPI profiles from a complete, verified group of paired histories."""
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def ranks(lines, prefix, n):
    table = {}
    for line in lines:
        if line.startswith(prefix+" "):
            _, k, *values = line.split()
            i = int(k)
            require(i not in table, prefix+" repeated rank")
            table[i] = values
    require(set(table) == set(range(n)), prefix+" rank coverage")
    return table


def step(text, i, a):
    n = 8
    lines = text.splitlines()
    require(lines[0].startswith(f"particle-blocks step={i} ") and
            float(lines[0].split()[2][2:]) == a, "clock identity")
    for tokens in ranks(lines, "MPI_BALANCE", n).values():
        require(tokens == ["CountedSinglePass"], "placement")
    for tokens in ranks(lines, "MPI_TEAM", n).values():
        require(tokens == ["1"], "one compute thread")
    for k, tokens in ranks(lines, "MPI_DOMAIN", n).items():
        require(list(map(int, tokens)) == [n, 0, k, n], "one shared memory domain")
    rss = [int(x[0]) for x in ranks(lines, "MPI_PEAK", n).values()]
    phases = defaultdict(dict)
    for line in lines:
        if not line.startswith("MPI_PHASE "):
            continue
        row = line.split(maxsplit=9)
        k, calls, ns, _, comm, sent, got, red = map(int, row[1:9])
        phase = row[9]
        require(k not in phases[phase] and calls > 0 and 0 <= comm <= ns,
                f"phase {phase} of step {i}")
        phases[phase][k] = (ns, comm, sent, got, red, calls)
    fields = {"all": "driver", "source step": "source", "source cells": "cells",
              "gravity": "gravity", "save checkpoint": "save"}
    if i > 1:
        fields["load checkpoint"] = "load"
    else:
        require("load checkpoint" not in phases, "unexpected initial load")
    out = dict(step=i, a=a, peak_bytes=max(rss), missing_peaks=rss.count(0), load_ns=0)
    for phase, name in fields.items():
        phase_rows = phases[phase]
        require(set(phase_rows) == set(range(n)), f"step {i} missing ranks for {phase}")
        elapsed, comm, sent, got, red, calls = zip(*phase_rows.values())
        require(sum(sent) == sum(got), "unbalanced payload "+phase)
        out[name+"_ns"] = max(elapsed)
        if name in ("source", "cells", "driver", "load"):
            require(set(calls) == {1}, "invocations "+phase)
        if name == "driver":
            out.update(rank_ns=sum(elapsed), peer_ns=sum(comm), sent_bytes=sum(sent)*8,
                       reduction_bytes=sum(red)*8)
        if name == "cells":
            out.update(local_mean_ns=sum(elapsed)/n)
    return out


def measure(name, job):
    path = name+".log"
    require(digest(path) == job["progress"], name+" trace digest")
    data = Path(path).read_text()
    intervals = re.split(r"(?m)(?=^particle-blocks step=)", data)[1:]
    epochs = job["epochs"]
    require(len(intervals) == len(epochs) == job["steps"], name+" steps")
    records = [step(text, i, a) for i, (text, a) in enumerate(zip(intervals, epochs), 1)]

    def total(field):
        return sum(r[field] for r in records)

    ns = total("driver_ns")
    summary = dict(steps=len(records), max_rank_peak_bytes=max(r["peak_bytes"] for r in records),
                   unavailable_peaks=total("missing_peaks"), driver_s=ns/1e9,
                   mean_step_s=ns/(1e9*len(records)), peer_share=total("peer_ns")/total("rank_ns"),
                   local_imbalance=total("cells_ns")/total("local_mean_ns"),
                   logical_sent_bytes=total("sent_bytes"), reduction_bytes=total("reduction_bytes"))
    for phase in ("source", "cells", "gravity", "load", "save"):
        summary[phase+"_share"] = total(phase+"_ns")/ns
    return summary, [dict(case=name, **row) for row in records]


def main(plan, source):
    require(digest("timing-input.json") == plan and digest(__file__) == source, "timing inputs")
    jobs = json.loads(Path("timing-input.json").read_bytes())
    summary = dict(source=source, plan=plan, profiles={}, groups={})
    rows = []
    for name, job in sorted(jobs.items()):
        summary["profiles"][name], measurements = measure(name, job)
        rows.extend(measurements)
    for side in sorted({v["side"] for v in jobs.values()}):
        for mode in ("zero", "fine"):
            for n in (27, 54):
                names = [name for name, j in jobs.items()
                         if (j["side"], j["background"], j["steps"]) == (side, mode, n)]
                require(sorted(jobs[name]["seed"] for name in names) ==
                        ([17] if side == 32 else [17, 18, 19]), "missing timing control")
                series = [summary["profiles"][name] for name in names]
                summary["groups"][f"{side}-{mode}-{n}"] = {
                    k: median(r[k] for r in series) for k in series[0]}
    with open("intervals.csv", "w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary.update(intervals=digest("intervals.csv"), process_reports=8*len(rows))
    Path("timing.json").write_text(json.dumps(summary, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest("timing.json"), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
