"""Audit sparse vector exchanges, identical fields, costs and CPU placement."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from audit import require, trace
from halo.verify import FIELDS, halos, segment, stats
from projection.verify import projected
from stencil.verify import check_run


def indices(spec):
    result = []
    for item in spec.split(","):
        a, _, b = item.partition("-")
        result.extend(range(int(a), int(b or a) + 1))
    return result


def pack(folder):
    run = json.loads((folder / "run.json").read_bytes())
    # Remove hostnames but preserve a single mapping across every job.
    placement = (folder.parent / f"placement-{run['job']}.txt").read_text().splitlines()
    hosts = set()
    jobs = {}
    for line in placement:
        if line.startswith("job="):
            key = line[4:]
            jobs[key] = []
        else:
            _, name, mask = re.match(r"(\s*)Nodes=(\S+) CPU_IDs=([0-9,-]+)", line).groups()
            span = re.fullmatch(r"(.+)\[([0-9,-]+)\]", name)
            names = [name]
            if span:
                prefix, spec = span.groups()
                width = len(re.split("[-,]", spec)[0])
                names = [prefix + str(i).zfill(width) for i in indices(spec)]
            hosts.update(names)
            jobs[key].extend((host, cpu) for host in names for cpu in indices(mask))
    nodes = sorted(hosts)
    run["placement"] = {job: [[nodes.index(node), cpu] for node, cpu in pins]
                        for job, pins in jobs.items()}
    for tag, part in run["runs"].items():
        part["reports"] = []
        for rank in range(part["ranks"]):
            stem = folder / f"{tag}-{rank}"
            lines = stem.with_suffix(".log").read_text().splitlines()
            binding, = [json.loads(v[8:]) for v in lines if v.startswith("binding ")]
            part["reports"].append(dict(
                node=nodes.index(binding["node"]), cpus=binding["cpus"],
                trace=stem.with_suffix(".txt").read_text(),
                halo=[v for v in lines if v.startswith("openmhd-halo ")],
                stats=[v for v in lines if v.partition(" ")[0] in FIELDS],
                predict=[v for v in lines if v.startswith(("GAS ", "FOLD "))],
                screen=[v for v in lines if v.startswith("SCREEN ")],
                vectors=[v for v in lines if v.startswith("VECTORS ")]))
    return run


def placement(run):
    all_pins = set()
    for pins in run["placement"].values():
        bound = {tuple(v) for v in pins}
        require(bound and len(bound) == len(pins) and not all_pins & bound,
                "overlap between simultaneous jobs")
        all_pins.update(bound)
    return {tuple(v) for v in run["placement"][str(run["job"])]}


def serial_trace(part, n):
    ledger, ticks = trace(part["reports"][0], 0, 16, False)
    for k, row in enumerate(ticks, 1):
        time, tick, scale, closes, faces, solves, rho, p, gcl, budget, residual, digest = row
        require(float(time) == k/8192 and int(scale) == 1 << 20 and
                int(tick) == ((k-1) % 4 + 1) * (1 << 18), "physical or dyadic clock")
        require(ledger[k-1][0] == (n if k % 4 else 0) and ledger[k-1][2:] == (0, 0, 0)
                and ledger[1][1] > 0 and int(closes) == (0 if k % 2 else n//2 if k % 4 else n)
                and int(solves) == 3*n and 0 <= int(faces) <= 3*n
                and (k % 4 or int(faces) == 3*n), "wave schedule")
        require(all(0 < float(v) < math.inf for v in (rho, p))
                and 0 <= float(gcl) <= 1e-12 and 0 <= float(budget) <= 1e-10
                and 0 <= float(residual) <= 1e-9 and re.fullmatch("[a-f0-9]{64}", digest),
                "physical gate or image hash")
    return ticks, ledger, 4, n, 3*n


def vectors(part, result):
    keys = {"screen-row", "screen-column"}
    reports = part["reports"]
    nodes = [r["node"] for r in reports]
    require(set(nodes) == {0, 1} and nodes.count(0) == nodes.count(1), "unequal node populations")
    # Producer-side subscriptions and measured consumer deliveries
    # are counted separately for each direction and each domain.
    totals = {k: [[0]*4 for _ in range(2)] for k in keys}
    payload = 0
    seconds = []
    for rank, row in enumerate(reports):
        seen = set()
        node = nodes[rank]
        traffic = halos(row, rank)
        for line in row["vectors"]:
            label, r, leader, key, *data = line.split()
            require(label == "VECTORS" and int(r) == rank and int(leader) == nodes.index(node)
                    and key in keys and key not in seen, "wrong relay, rank or stage")
            seen.add(key)
            direct, unique, incoming, forwarded = map(int, data)
            require(all(int(v) >= 0 and int(v) % 24 == 0 for v in data)
                    and unique <= direct <= unique * nodes.count(1-node)
                    and incoming + forwarded <= traffic[key][1], "invalid node traffic")
            records = [line.split() for line in row["screen"] if line.split()[3] == key]
            produced = 24 * sum(int(v[4]) * int(v[6]) for v in records)
            sent = 24 * sum(int(v[4]) * int(v[9]) for v in records)
            local_peers = nodes.count(node)-1
            if part["policy"] == "relay":
                require(unique <= sent <= (produced+incoming)*local_peers + unique,
                        "local or forwarded send capacity")
            else:
                require(direct <= sent <= produced*local_peers + direct and forwarded == 0,
                        "direct send capacity")
            payload += traffic[key][1]
            for i, v in enumerate(data):
                totals[key][node][i] += int(v)
        require(seen == keys, "missing vector traffic")
        seconds.append(sum(float(v.split("payload_seconds=")[1])
                           for v in row["halo"] if any(f"stage={key} " in v for key in keys)))
    require(payload == result["vector_bytes"], "vector bytes")
    direct_route = part["policy"] == "direct"
    for pair in totals.values():
        for i, (direct, unique, _, _) in enumerate(pair):
            _, _, incoming, forwarded = pair[1-i]
            require(incoming == (direct if direct_route else unique) and
                    direct == incoming + forwarded, "cross-domain fan-out")
    direct, unique, incoming, forwarded = map(sum, zip(*(v for pair in totals.values() for v in pair)))
    require(direct >= unique > 0 and (part["ranks"] <= 2 or direct > unique), "empty relay comparison")
    result.update(direct_bytes=direct, unique_bytes=unique, cross_bytes=incoming,
                  forwarded_bytes=forwarded, max_vector_seconds=max(seconds))


def schedule(phase, ranks):
    if phase == "measure":
        return {f"{policy}{i}": (policy, ranks, 16//ranks)
                for i in range(3) for policy in ("direct", "relay", "stencil")}
    cases = {"serial": ("forced", 1, 1)}
    if phase == "preflight":
        cases.update(direct=("direct", 16, 1), relay=("relay", 16, 1),
                     prefix=("relay", 4, 1), restart=("relay", 16, 1))
    return cases


def matched_sends(part, direct):
    """Check all actual forwards before replaying the direct graph auditor.

    The direct-only auditor bounds sends by producer count. Relays
    can forward other owners' data. Match an observed direct trace
    with the same recipients, calls and row counts, and independently
    check the excess sends at each rank and at each action.
    """
    balance = {}
    peers = part["ranks"]//2-1
    for rank, (live, base) in enumerate(zip(part["reports"], direct["reports"], strict=True)):
        totals = {key: 0 for key in ("screen-row", "screen-column")}
        for post, pre in zip(live["screen"], base["screen"], strict=True):
            current, original = post.split(), pre.split()
            key = current[3]
            require(current[:-1] == original[:-1], "different vector subscriptions")
            if key not in totals:
                require(current == original, "different scalar path")
                continue
            calls, _, source, _, incoming, sent = map(int, current[4:])
            require(0 <= sent <= (peers+1)*source + peers*incoming, "relay capacity")
            diff = sent-int(original[-1])
            totals[key] += 24*calls*diff
            index = (key, int(current[2]))
            balance[index] = balance.get(index, 0) + diff
        for line in live["vectors"]:
            _, r, _, key, goal, unique, received, _ = line.split()
            # Each sender replaces duplicate remote sends with one per
            # domain. Only real cross-domain receives can be forwarded.
            outgoing = totals[key] + int(goal)-int(unique)
            require(int(r) == rank and 0 <= outgoing <= int(received)*peers, "forwarded row count")
        # Only the outgoing count can differ. The copy used by the
        # direct-only verifier now carries the measured original sends.
        live["screen"] = base["screen"]
    require(all(v == 0 for v in balance.values()), "lost or duplicate forward")


def verify(run, serial=None):
    phase, side = run["phase"], run["side"]
    require(phase in ("preflight", "serial", "measure") and side == (8 if phase == "preflight" else 16),
            "fixture")
    require(run["runner"] == hashlib.sha256((HERE/"run.py").read_bytes()).hexdigest() and
            re.fullmatch("[a-f0-9]{40}", run["source"]) and
            re.fullmatch("[a-f0-9]{64}", run["binary"]), "runner, source or binary")
    assigned = placement(run)
    parts = run["runs"]
    if phase == "measure":
        require(serial["phase"] == "serial" and serial["job"] == run["reference"] and
                all(serial[k] == run[k] for k in ("side", "runner", "source", "binary", "toolchain")),
                "serial reference")
        ranks = parts["direct0"]["ranks"]
        require(ranks in (4, 16), "rank count")
        ref = serial["runs"]["serial"]
    else:
        ranks = 16
        ref = parts["serial"]
    args = serial_trace(ref, side**3)
    require({k: (v["policy"], v["ranks"], v["threads"]) for k, v in parts.items()}
            == schedule(phase, ranks), "comparison matrix")
    result = {}
    for key, raw in parts.items():
        part = deepcopy(raw)
        pins = set()
        for row in part["reports"]:
            mask = {(row["node"], cpu) for cpu in row["cpus"]}
            require(len(mask) == len(row["cpus"]) == part["threads"] and mask <= assigned and
                    not mask & pins, "CPU placement")
            pins.update(mask)
            # The preceding numerical auditor expects one distinct CPU
            # per rank. Retain its check after verifying every worker above.
            row["cpus"] = row["cpus"][:1]
        if part["ranks"] == 16 or phase == "measure":
            require(pins == assigned, "unused CPUs")
        if key == "serial" or part["policy"] == "stencil":
            require(all(not r["screen"] and not r["vectors"] for r in part["reports"]),
                    "unexpected distributed correction")
            result[key] = (segment(part, key, "forced", *args) if key == "serial"
                           else check_run(part, "direct", *args))
        else:
            if part["policy"] == "relay":
                if key in ("prefix", "restart"):
                    older = HERE.parents[5] / "tests/reference/m3_moving_owners/727c5e6a4c/2144.json.gz"
                    direct = read(older)["segments"][key]
                else:
                    direct = parts[key.replace("relay", "direct")]
                matched_sends(part, direct)
            result[key] = projected(part, key, *args)
            vectors(raw, result[key])
    if phase != "serial":
        anchor = parts["direct" if phase == "preflight" else "direct0"]
        for key, part in parts.items():
            if key in ("serial", "prefix", "restart"):
                continue
            for r, (a, b) in enumerate(zip(anchor["reports"], part["reports"], strict=True)):
                original, trial = stats(a, r), stats(b, r)
                require(a["predict"] == b["predict"] and a["trace"] == b["trace"] and
                        all(original[k] == trial[k] for k in ("PLAN", "CLOSE", "WRITE")),
                        "changed cell work or fields")
                if part["policy"] == "stencil":
                    continue
                require(a["node"] == b["node"] and original["ROUTE"] == trial["ROUTE"]
                        and halos(a, r) == halos(b, r), "different destination payload")
                require([line.rsplit(" ", 1)[0] for line in a["screen"]] ==
                        [line.rsplit(" ", 1)[0] for line in b["screen"]] and
                        [line.split()[:6] for line in a["vectors"]] ==
                        [line.split()[:6] for line in b["vectors"]], "different subscriptions")
    return result


def summarize(run, results):
    summary = {}
    for policy in sorted({part["policy"] for part in run["runs"].values()}):
        samples = [results[k] for k, part in run["runs"].items()
                   if part["policy"] == policy and k not in ("prefix", "restart")]
        if not samples:
            continue
        row = dict(trials=len(samples), ranks=samples[0]["ranks"],
                   peak_kib=max(s["peak_kib"] for s in samples))
        for k in ("seconds", "max_advance_seconds", "max_vector_seconds"):
            if k in samples[0]:
                row[k] = median(s[k] for s in samples)
        for k in ("advance_bytes", "vector_bytes", "direct_bytes", "unique_bytes",
                  "cross_bytes", "forwarded_bytes", "actions", "products", "corner_count"):
            if k in samples[0]:
                require(len({s[k] for s in samples}) == 1, "variable workload")
                row[k] = samples[0][k]
        summary[policy] = row
    return summary


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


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
    serial = next((r for r in runs if r["phase"] == "serial"), None)
    for run in runs:
        result = verify(run, serial)
        print(json.dumps(dict(job=run["job"], summary=summarize(run, result)), allow_nan=False))


if __name__ == "__main__":
    main()
