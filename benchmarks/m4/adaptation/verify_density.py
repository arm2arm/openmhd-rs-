"""Replay mass choices, energy terms, native checkpoints and rank work independently."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

from verify_owners import ledger, require

DIV = ("cell_ls", "face_mean", "face_limited")
LAYOUT = {
    # (MPI ranks, first block, stop before). Zero MPI ranks denotes the serial driver.
    "pilot": (0, 0, 1), "pilot-mpi": (4, 0, 1), "pilot-fine": (0, 0, 1),
    "prefix": (2, 0, 8), "direct": (4, 0, 16), "restart": (4, 8, 16),
    "serial": (0, 0, 16), "fine": (0, 0, 16),
}


def entity(namespace, counter):
    return f"{namespace:016x}{counter:016x}"


def history(lines, *, pilot=False):
    live = {entity(40, i) for i in range(64)}
    created = {}
    lifetimes = []
    actions = Counter()
    blocks = []
    for i, line in enumerate(lines):
        tag, number, action, target, site, cells, *columns = line.split()
        require(tag == "DENSITY" and int(number) == i and len(columns) == 22, "block identity")
        values = list(map(float, columns))
        require(all(map(math.isfinite, values)), "nonfinite state")
        low, high, start, post, end = values[:5]
        before, after, final = (values[j:j+4] for j in (5, 9, 13))
        gas, dark, residual, pressure, gcl = values[-5:]
        require(0 < low <= high and pressure > 0 and 0 <= gcl <= 1e-12, "gas geometry")
        require(all(x >= 0 for row in (before, after, final) for x in row[1:]), "divergence norm")
        if i:
            require(start == last_energy and before == last_state, "discontinuous block history")
        last_energy, last_state = end, final
        require(abs(post-start) <= 1e-10 and abs(residual) <= 1e-10
                and end-post-gas-dark == residual, "mechanical budget")
        expected = "Merge" if low < 0.36/64 else "Split" if high > 1.45/64 else "Keep"
        require(action == expected, "mass trigger")
        if action == "Merge":
            require(target in live and site == target, "retired ID")
            live.remove(target)
            if target in created:
                lifetimes.append(i-created[target])
        elif action == "Split":
            require(target in live and site == entity(77, len(created)), "new ID")
            created[site] = i
            live.add(site)
        else:
            require(target == site == "-" and post == start and after == before, "no edit")
        require(len(live) == int(cells), "cell census")
        actions[action] += 1
        blocks.append(dict(action=action, target=target, site=site, cells=len(live),
                           min_mass=low, max_mass=high, mechanical=[start, post, end],
                           potential=[r[0] for r in (before, after, final)],
                           divergence=[r[1:] for r in (before, after, final)],
                           pressure=pressure, gcl=gcl, work=[gas, dark], residual=residual,
                           edit_energy=math.fsum([post-start, after[0]-before[0]]),
                           evolution_energy=math.fsum([end-post, final[0]-after[0]])))
    if pilot:
        require(len(blocks) == 1 and actions["Merge"] == 1, "initial merger")
    else:
        require(len(blocks) == 16 and min(actions["Merge"], actions["Split"]) >= 2,
                "repeated edit coverage")
    return dict(blocks=blocks, counts=dict(actions), retirement_age_blocks=lifetimes,
                next_block_retirements=lifetimes.count(1),
                min_pressure=min(b["pressure"] for b in blocks),
                max_gcl=max(b["gcl"] for b in blocks),
                max_budget=max(abs(b["residual"]) for b in blocks),
                peak_divergence={k: max(row[j] for b in blocks for row in b["divergence"])
                                 for j, k in enumerate(DIV)},
                exceedances={k: sum(row[j] > 1e-10 for b in blocks for row in b["divergence"])
                             for j, k in enumerate(DIV)},
                sum_edit=math.fsum(b["edit_energy"] for b in blocks),
                sum_evolution=math.fsum(b["evolution_energy"] for b in blocks))


def pending_coverage(segments):
    """Keep segment-level misses visible even if both full trajectories moved pending gas."""
    return {name: sum(w["sent_pending"] for w in item["windows"]) > 0
            for name, item in segments.items()}


def inspect(path, *, duo=False, fitted=False):
    reports, digests, records, owners = {}, {}, {}, {}
    layout = LAYOUT | ({"duo": (2, 0, 16)} if duo else {})
    fits = {}
    jobs = set()
    for name, (ranks, begin, end) in layout.items():
        folder = path/name
        job, run, nodes, tasks = (folder/"job").read_text().split()
        require(job.isdigit() and job not in jobs and run == name and int(tasks) == max(1, ranks)
                and int(nodes) == (2 if ranks == 4 or name == "duo" else 1), "job layout")
        jobs.add(job)
        data = (folder/"result").read_bytes()
        require(data and not (folder/"err").read_bytes(), "missing or failed case")
        digests[name] = hashlib.sha256(data).hexdigest()
        lines = (folder/"log").read_text().splitlines()
        records[name] = [row for row in lines if row.startswith("DENSITY ")]
        owners[name] = [row for row in lines if row.startswith("OWNER ")]
        fits[name] = [row for row in lines if row.startswith("FIT ")]
        require(len(records[name]) == end-begin and len(owners[name]) == 16*ranks*(end-begin)
                and len(fits[name]) == (end-begin if fitted else 0)
                and len(lines) == len(records[name])+len(owners[name])+len(fits[name]),
                "record count")
    for run in (("direct", "restart", "duo") if duo else ("direct", "restart")):
        require(digests[run] == digests["serial"], "mixed checkpoint mismatch")
    require(digests["pilot"] == digests["pilot-mpi"], "pilot checkpoint mismatch")
    for run in ("serial", "fine"):
        reports[run] = history(records[run])
    segments = {}
    for name, (ranks, begin, end) in layout.items():
        reference = "fine" if "fine" in name else "serial"
        require(records[name] == records[reference][begin:end], "changed trajectory")
        require(fits[name] == fits[reference][begin:end], "changed fit trajectory")
        if ranks:
            sizes = {i: reports[reference]["blocks"][i//4]["cells"]
                     for i in range(begin*4, end*4)}
            segments[name] = ledger(owners[name], ranks, sizes)
    require(segments["direct"]["windows"][:4] == segments["pilot-mpi"]["windows"]
            and segments["direct"]["windows"][32:] == segments["restart"]["windows"],
            "changed rank work")
    for a, b in zip(segments["prefix"]["windows"], segments["direct"]["windows"]):
        require(a["due"] == b["due"] and a["pending"] == b["pending"], "prefix work")
    if duo:
        for short, whole, start, stop in (("prefix", "duo", 0, 32),
                                          ("restart", "direct", 32, 64)):
            matched = [row for row in owners[whole] if start <= int(row.split()[2]) < stop]
            require(sorted(owners[short]) == sorted(matched), "rank-local work changed")
    report = dict(checkpoints=digests, segments=segments, histories=reports,
                  pending_coverage=pending_coverage(segments))
    if fitted:
        report["fits"] = {name: fits[name] for name in ("serial", "fine")}
    return report


if __name__ == "__main__":
    result = inspect(Path(sys.argv[1]))
    print(json.dumps(result, indent=2, allow_nan=False))
    missing = [k for k, covered in result["pending_coverage"].items() if not covered]
    if missing:
        raise SystemExit("no pending transfers: " + ", ".join(missing))
