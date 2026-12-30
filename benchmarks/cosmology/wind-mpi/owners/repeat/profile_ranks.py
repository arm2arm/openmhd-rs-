"""Reduce per-rank MPI profiles from the six verified 32³ direct runs. No solver launch."""
from dataclasses import dataclass
import json
from statistics import median

import check
from check import HERE, RECORDS, require

# Sequential children of Universe::form_stars. Do not add their nested timers.
CHILDREN = ("source cells", "route births", "wind pairs", "sink transfer", "mass refresh")
PHASES = ("all", "orbit and gas", "source step", "save checkpoint", *CHILDREN)


@dataclass(frozen=True)
class Phase:
    invocations: int
    elapsed: int
    calls: int
    communication: int
    sent: int
    received: int
    reduced: int


def ranks(text, size):
    peaks = {}
    phases = {i: {} for i in range(size)}
    for line in text.splitlines():
        if line.startswith("MPI_PEAK "):
            _, number, amount = line.split()
            index = int(number)
            require(index in phases and index not in peaks and int(amount) > 0, "missing or repeated VmHWM")
            peaks[index] = int(amount)
        if line.startswith("MPI_PHASE "):
            _, number, *values, label = line.split(maxsplit=9)
            index = int(number)
            require(index in phases and label not in phases[index], "phase identity")
            require(len(values) == 7 and all(v.isdecimal() for v in values), "phase counters")
            row = Phase(*map(int, values))
            require(row.communication <= row.elapsed, "peer time exceeds elapsed")
            phases[index][label] = row
    require(peaks.keys() == phases.keys(), "missing memory report")
    for labels in phases.values():
        for label in PHASES:
            expected = {"all": 1, "save checkpoint": 3}.get(label, 2)
            require(label in labels and labels[label].invocations == expected, label)
        for key in ("elapsed", "communication", "sent", "received", "reduced", "calls"):
            total = getattr(labels["source step"], key)
            children = sum(getattr(labels[name], key) for name in CHILDREN)
            require(total >= children, "overlap in source " + key)
    for label in PHASES:
        require(sum(p[label].sent - p[label].received for p in phases.values()) == 0,
                "remote delivery mismatch for " + label)
    return peaks, phases


def measure(job, size, expected):
    peaks, rows = ranks(job["progress"], size)
    slow = max(rows, key=lambda i: rows[i]["source step"].elapsed)
    parent = rows[slow]["source step"]
    require(parent.elapsed == expected["max_source_ns"], "source time")
    require(max(p["wind pairs"].elapsed for p in rows.values()) == expected["max_wind_ns"], "wind time")
    parts = {label: rows[slow][label].elapsed for label in CHILDREN}
    parts["other"] = parent.elapsed - sum(parts.values())
    peer = [p["source step"].communication for p in rows.values()]
    peers = {name: sum(p[name].communication for p in rows.values()) for name in PHASES}
    durations = {name: sum(p[name].elapsed for p in rows.values()) for name in PHASES}
    cells = [p["source cells"].elapsed for p in rows.values()]
    routing = [p["route births"].elapsed for p in rows.values()]
    pair = [a + b for a, b in zip(cells, routing, strict=True)]
    return dict(job=job["name"], high_water_bytes=max(peaks.values()),
                phase_max_ns={name: max(p[name].elapsed for p in rows.values()) for name in PHASES},
                source_rank=slow, source_parts_ns=parts,
                source_peer_ns=[min(peer), max(peer)],
                peer_fraction={name: peers[name] / durations[name] for name in PHASES},
                refresh_peer_rank_ns=peers["mass refresh"] / size,
                cell_refresh_fraction=(parts["source cells"] + parts["mass refresh"]) / parent.elapsed,
                cells_spread_ns=max(cells) - min(cells),
                cells_and_routing_spread_ns=max(pair) - min(pair),
                sent_bytes=8 * sum(p["source step"].sent for p in rows.values()),
                refresh_bytes=8 * sum(p["mass refresh"].sent for p in rows.values()),
                wind_bytes=8 * sum(p["wind pairs"].sent for p in rows.values()))


def report():
    verified = check.report()
    require(verified == json.loads((HERE / "results.json").read_bytes()), "parent study")
    jobs = json.loads((HERE.parent / "evidence/large.json").read_bytes())
    jobs.update(json.loads((RECORDS / "runs.json").read_bytes()))
    output = {}
    for size in (4, 8):
        trials = verified["timing"][f"large{size}"]["trials"]
        data = [measure(jobs[k + str(size)], size, t)
                for k, t in zip(("large", "second", "third"), trials, strict=True)]
        for field in ("sent_bytes", "refresh_bytes", "wind_bytes"):
            require(len({x[field] for x in data}) == 1, "fixed-layout " + field)
        typical = {key: median(x[key] for x in data) for key in (
            "high_water_bytes", "cells_spread_ns", "cells_and_routing_spread_ns")}
        for family in ("phase_max_ns", "peer_fraction"):
            typical[family] = {name: median(x[family][name] for x in data) for name in PHASES}
        output[str(size)] = dict(trials=data, medians=typical)
    return output


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
