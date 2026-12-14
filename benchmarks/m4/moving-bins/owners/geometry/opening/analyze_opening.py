"""Replay work, phase times, pending state and communication during window opening."""
import argparse
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from geometry.replay import inspect, match, pack as pack_drift, placement, read
from geometry.replay import reference, require, segment, sha

SOURCE = "22959bc2a3f6db6d890a6f2a1854e02c6a5d951b"
PHASES = ("wave", "gas", "serial", "clip", "window", "prefix", "wide", "restart")


def pack(folder):
    run = pack_drift(folder)
    for name, part in run["runs"].items():
        for r, record in enumerate(part["reports"]):
            raw = (folder/f"{name}-{r}.log").read_text().splitlines()
            record["window"] = [s for s in raw if s.startswith("WINDOW ")]
    return run


def nanoseconds(x):
    require(re.fullmatch(r"[0-9]+\.[0-9]{9}", x), "invalid phase time")
    return int(x.replace(".", ""))


def summarize(part, name, problem, *args):
    # The earlier auditor checks drift support, native tick identities,
    # ledger totals, forecasts, physical bounds and total receive bytes.
    row = inspect(part, name, problem, *args)
    ranks = part["ranks"]
    offset = 2 if name == "restart" else 0
    active = part["opening"] and problem == "irregular"
    cost = []
    tasks = []
    inventory = []
    for r, rank in enumerate(part["reports"]):
        times = [0, 0, 0]
        work = 0
        sizes = []
        for k, (line, phase) in enumerate(zip(rank["window"], rank["phase"], strict=True)):
            fields = line.split()
            require(len(fields) == 12 and fields[:3] == ["WINDOW", str(r), str(k+1)],
                    "wrong opening rank or tick")
            predicted, proven, clips, bodies, proofs, verdicts = map(int, fields[3:9])
            stamp = list(map(nanoseconds, fields[9:]))
            setup = nanoseconds(phase.split()[7])
            start = (offset+k) % 4 == 0
            require(sum(stamp) <= setup and (not start or stamp[2] > 0) and
                    (start or not any(stamp)), "unaccounted opening time")
            require((stamp[1] > 0) == (start and problem != "wave"), "restaging time")
            times = [x+y for x, y in zip(times, stamp)]
            if start and active:
                # One unit per site before CFL bins can be assigned.
                require((predicted, proven) == (128//ranks, 64//ranks), "opening work split")
                require((clips, proofs, verdicts) == (128, 64, 64*33) and bodies > 0,
                        "opening inventory")
            else:
                require(not any((predicted, proven, clips, bodies, proofs, verdicts)),
                        "spurious opening exchange")
            work += predicted + proven
            sizes.append((clips, bodies, proofs, verdicts))
        tasks.append(work)
        cost.append(times)
        inventory.append(sizes)
    packets = []
    motion = checks = 0
    for group in zip(*inventory, strict=True):
        require(len(set(group)) == 1, "opening count disagreement")
        clips, bodies, proofs, verdicts = group[0]
        # Two Lloyd exchanges and one tile of path verdicts. The field
        # and drift packets are unchanged and audited independently.
        clip_bytes = (ranks-1)*(bodies + 17*clips + 2*8*ranks) if clips else 0
        path_bytes = (ranks-1)*(verdicts + 17*proofs + 8*ranks) if proofs else 0
        motion += clip_bytes
        checks += path_bytes
        packets.append(clip_bytes+path_bytes)
    require(sum(tasks) == sum(c+p for c, _, p, _ in inventory[0]), "opening coverage")
    for field, column in zip(("motion", "restaging", "proof"), zip(*cost), strict=True):
        row[field+"_seconds"] = max(column)/1e9
    row.update(opening_tasks=tasks, prediction_bytes=motion, proof_bytes=checks,
               opening_packets=packets)
    return row


def compare(before, after, baseline, opened):
    # match() charges the added producer work and bytes on top of the
    # matched baseline. Here the only extra work occurs before the drift.
    require(opened["local_tasks"] == baseline["local_tasks"] and
            opened["packets"] == baseline["packets"], "different drift work")
    changes = dict(opened, local_tasks=opened["opening_tasks"],
                   packets=opened["opening_packets"], certificate_bytes=sum(opened["opening_packets"]))
    match(before, after, baseline, changes)


def verify(runs):
    require(set(runs) == set(PHASES), "missing job")
    binary = runs["serial"]["binary"]
    require(re.fullmatch("[0-9a-f]{64}", binary), "driver digest")
    require(runs["restart"]["prefix"] == runs["prefix"]["job"], "wrong restart input")
    results = {}
    seen = set()
    for phase in PHASES:
        run = runs[phase]
        problem = phase if phase in ("gas", "wave") else "irregular"
        require(run["source"] == SOURCE and run["phase"] == phase and run["problem"] == problem
                and run["runner"] == sha(HERE/"run.py") and run["binary"] == binary
                and run["toolchain"] == runs["serial"]["toolchain"] and run["job"] not in seen,
                "wrong source or problem")
        seen.add(run["job"])
        assigned = placement(run)
        schedule = [phase] if problem == "irregular" else ["serial", "clip", "window"]
        require(list(run["runs"]) == schedule, "wrong case sequence")
        ref = (runs["serial"] if problem == "irregular" else run)["runs"]["serial"]
        args = reference(ref, problem, 64 if problem == "irregular" else 512)
        rows = results[phase] = {}
        for name, part in run["runs"].items():
            serial = name == "serial"
            want = {"serial": (1, 1), "prefix": (2, 1), "wide": (8, 2)}.get(name, (4, 2))
            require((part["ranks"], part["threads"]) == want and len(part["reports"]) == want[0]
                    and part["policy"] == ("forced" if serial else "assembly")
                    and part["clipped"] == (not serial)
                    and part["opening"] == (name not in ("serial", "clip")), "rank setup")
            mask = set()
            for row in part["reports"]:
                pins = {(row["node"], cpu) for cpu in row["cpus"]}
                require(len(pins) == len(row["cpus"]) == want[1] and not mask & pins
                        and pins <= assigned, "worker placement")
                mask.update(pins)
            if serial:
                rows[name] = segment(part, name, "forced", *args)
            else:
                require(mask == assigned and len({node for node, cpu in mask}) == 2, "node assignment")
                rows[name] = summarize(part, name, problem, *args)
    for problem in ("wave", "gas", "irregular"):
        a, b = ("clip", "window") if problem == "irregular" else (problem, problem)
        compare(runs[a]["runs"]["clip"], runs[b]["runs"]["window"],
                results[a]["clip"], results[b]["window"])
    full = results["window"]["window"]
    suffix = results["restart"]["restart"]
    require(full["cuts"] == suffix["cuts"] and all(full[key][2:] == suffix[key]
            for key in ("steps", "packets", "opening_packets")), "restart work differs")
    for result in results.values():
        for row in result.values():
            if "packets" in row:
                del row["steps"], row["packets"], row["opening_packets"]
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--pack", nargs="+", type=Path)
    options = parser.parse_args()
    if options.pack:
        options.data.mkdir(exist_ok=True, parents=True)
        for folder in options.pack:
            run = pack(folder)
            body = json.dumps(run, separators=(",", ":"), allow_nan=False).encode()
            (options.data / f"{run['job']}.json.gz").write_bytes(gzip.compress(body, mtime=0))
    runs = [read(f) for f in sorted(options.data.glob("*.json.gz"))]
    require(len(runs) == len(PHASES), "unexpected run count")
    result = verify({r["phase"]: r for r in runs})
    print(json.dumps(result, allow_nan=False, sort_keys=True))


if __name__ == "__main__":
    main()
