"""Read the archived Open MPI and MPICH runs, with no MPI dependency."""
from collections import Counter
import gzip
import json
import math
from pathlib import Path
from statistics import median
import sys
import zipfile

from allocation import require, sha

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/m4/moving-bins/owners/scaling/compact"))
from compare_checkpoints import compare, survey, word  # noqa: E402

SOURCE = "2244a9b5d9d5bc72b829ab573197efc99a6d8665"
BINARY = "5198e5bdcd3430d8d98efbe731ed953665b62f6f0fad43b926ee863b22271e6e"
OLD_BINARY = "e27aaaf34344fe9d7bf6a573bf127a72bda2adaec9cf9fe660203c8a95e5cc51"
DATA = ROOT / "tests/reference/m3_collective_restart" / SOURCE[:10]
PRIOR = ROOT / "tests/reference/m3_first_ring_keys/ec8e522699"


def matrix():
    yield "serial8", 1, 1, -1
    yield "serial4", 1, 1, -1
    yield "small2", 2, 2, -1
    yield "small4", 4, 2, 3
    yield "forged4", 4, 2, 3
    yield "absent4", 4, 2, 4
    yield "full96", 96, 1, -1
    yield "p8", 8, 2, -1
    yield "p96", 96, 1, -1
    for i in (1, 2, 3):
        for r in (96, 8):
            for mode in (("collective", "old") if i == 2 else ("old", "collective")):
                reader = [-1, r-1, 0, r//2][i] if mode == "collective" else -1
                yield f"{mode}{r}-{i}", r, (1 if r == 96 else 2), reader


def seconds(clock):
    h, m, s = map(int, clock.split(":"))
    require(0 <= h < 24 and 0 <= m < 60 and 0 <= s < 60, "scheduler clock")
    return (h*60 + m)*60 + s


def schedule(table, cases):
    require(set(table) == set(cases) | {"test", "build"}, "scheduled cases")
    require(len({v[0] for v in table.values()}) == len(table), "separate Slurm jobs")
    ends = {}
    for k in ("test", "build"):
        require(seconds(table[k][1]) < seconds(table[k][2]), "build and test times")
    ready = max(seconds(table[k][2]) for k in ("test", "build"))
    for name in cases:
        job, begin, end = table[name]
        require(job == int(cases[name]["job"]), "case allocation")
        start = seconds(begin)
        ends[name] = seconds(end)
        require(ready <= start < ends[name], "allocation times")
        if name == "full96":
            require(start >= ends["serial8"], "serial reference incomplete")
        if name != "serial8":
            ready = ends[name]
        case = cases[name]
        wall = case["seconds"] if name == "serial8" and "seconds" in case else case["elapsed_ns"]/1e9
        require(0 < wall <= ends[name] - start + 1, "wall time outside allocation")


def serial_rows(case, side):
    rows = [s.split() for s in case["ranks"][0]["trace"] if s.startswith("TICK ")]
    require(len(rows) == 16, "serial updates")
    for step, row in enumerate(rows):
        require(row[1:3] == ["0", str(step+1)], "serial rank and update")
        phase = step % 4
        require(len(row) == 20 and len(row[-1]) == 64, "native digest")
        require(int(row[3]) == (0 if phase == 3 else side**3), "serial active cells")
        pending = (32 if side == 4 else 128) if phase in (1, 2) else 0
        require(int(row[4]) == pending, "serial pending cells")
        require(float(row[8]) == (step+1)*2.**(-23 if side == 4 else -27), "update time")
        require(list(map(int, row[9:11])) == [262144*(phase+1), 1048576], "local clock")
        require(all(math.isfinite(float(x)) for x in row[8:19]), "finite diagnostics")
        require(min(map(float, row[14:16])) > 0, "positive density and pressure")
        require(all(0 <= float(x) <= b for x,b in zip(row[16:19], (1e-12, 1e-10, 1e-9))), "numerical limits")
    return rows


def history(records, ref, offset):
    """Match the full diagnostic and digest sequence, including idle ranks."""
    totals = [[0] * 5 for _ in ref]
    start = [0] * 5
    for i, record in enumerate(records):
        trace = record.get("resume", []) + record["trace"]
        resume = [s.split() for s in trace if s.startswith("RESUME ")]
        require(len(resume) == int(offset != 0), "resume coverage")
        if resume:
            require(resume[0][1] == str(i) and len(resume[0]) == 7, "resume rank")
            for j, v in enumerate(resume[0][2:]):
                require(int(v) >= 0, "initial rank counts")
                start[j] += int(v)
        trace = [s.split() for s in trace if s.startswith("TICK ")]
        require(len(trace) == len(ref), "rank updates")
        for t, (run, baseline) in enumerate(zip(trace, ref)):
            require(run[:3] == ["TICK", str(i), str(t+1)] and run[8:] == baseline[8:], "serial physical trace")
            for j, v in enumerate(run[3:8]):
                require(int(v) >= 0, "rank count")
                totals[t][j] += int(v)
    for counts, baseline in zip(totals, ref):
        require(counts[:2] == list(map(int, baseline[3:5])), "active and pending cells")
        require(counts[2] == counts[3] and counts[4] <= counts[2], "cell transfers")
    if offset:
        require(start[:2] == list(map(int, ref[0][3:5])), "restored pending records")
        require(start[2] == start[3] and start[4] <= start[2], "restart transfer")


def placement(records, nodes, workers):
    by_node = Counter()
    seen = set()
    for rank in records:
        node = rank["node"]
        require(0 <= node < nodes, "node ID")
        by_node[node] += 1
        cpus = [rank["core"]] if "core" in rank else rank["cpus"]
        require(len(cpus) == workers, "worker count")
        for cpu in cpus:
            require(cpu >= 0 and (node, cpu) not in seen, "CPU placement")
            seen.add((node, cpu))
    require(len(by_node) == nodes and all(n*nodes == len(records) for n in by_node.values()), "node split")


def timings(records, reader, pending):
    collective = reader >= 0
    values, memory, received = [], [], 0
    for i, rank in enumerate(records):
        cost = rank["cost"].split()
        require(cost[:2] == ["COST", str(i)] and len(cost) == 6, "cost row")
        require(float(cost[2]) > 0 and int(cost[3]) > 0 and int(cost[5]) > 0, "cost")
        memory.append(int(cost[3]))
        received += int(cost[5])
        require(len(rank["timing"]) == 1, "restart timing")
        fields = rank["timing"][0].split()
        if collective:
            require(len(fields) == 11 and fields[:4] == ["RESTART", str(i), str(reader), "2"], "reader and ticks")
            parent, clock = map(int, fields[4:6])
            require(parent == word(pending, 32) and 0 < clock < parent, "transferred sections")
            # Header, parent length and witness length are outside these sections.
            witness = 40 + parent + clock
            require(witness + 40 < len(pending) and
                    word(pending, witness) == len(pending)-witness-40, "pending witness length")
            fields = fields[6:]
        else:
            require(len(fields) == 4 and fields[:2] == ["SERIAL_RESTART", str(i)], "original timing")
            fields = fields[2:]
        values.append([int(x)/1e9 for x in fields])
        require(all(t > 0 for t in values[-1]), "timing values")
    return dict(restart=max(map(sum, values)), phases=list(map(max, zip(*values))),
                peak=max(memory)/1024, traffic=received, sections=[parent,clock] if collective else [])


def check_files(native, cases, binary, side, prefix):
    serial = f"serial{side}"
    final = native[serial]
    pending = native[prefix]
    for name in (prefix, serial):
        survey(native[name], binary)
        require(sha(native[name]) == cases[name]["checkpoint"], "stored checkpoint hash")
    reference = serial_rows(cases[serial], side)
    require(sha(final) == reference[-1][-1] and sha(pending) == reference[1][-1], "serial digests")
    return reference


def reject(case, pending, name):
    require(not case["ranks"] and case["exit"] > 0 and "checkpoint" not in case, "rejected run")
    require(case["before"] == sha(pending), "rejection parent")
    if name == "forged4":
        altered = bytearray(pending[:-32])
        altered[-1] ^= 1
        require(case["changed"] == sha(altered + bytes.fromhex(sha(altered))), "resealed edit")
        require(case["rejection"] == "MPI ranks disagree on the input generation or work ownership", "collective failure")
    else:
        require(case["rejection"] == "invalid moving checkpoint reader", "invalid reader")


def openmpi(doc, native):
    cases = doc["cases"]
    expected = list(matrix())
    require(set(cases) == {s[0] for s in expected}, "control and pair inventory")
    schedule(doc["schedule"], {k[0]: cases[k[0]] for k in expected})
    for f in ("allocation.py", "job.sh", "submit.sh"):
        require(doc["inputs"][f] == sha((HERE / f).read_bytes()), "runner identity")
    require(doc["inputs"]["case.py"] == sha((PRIOR / "slurm_case.py.txt").read_bytes()), "rank wrapper")
    refs = {n: check_files(native, cases, BINARY, n, p) for n,p in ((4,"small2"),(8,"p8"))}
    old = gzip.decompress((PRIOR / "openmpi.bin.gz").read_bytes())
    require(compare(old, native["serial8"], OLD_BINARY, BINARY) == 86478, "prior Open MPI final state")
    previous = json.loads(gzip.decompress((PRIOR / "slurm.json.gz").read_bytes()))
    require([r[8:-1] for r in serial_rows(previous["serial"], 8)] ==
            [r[8:-1] for r in refs[8]], "prior 8-cubed trajectory")
    measured = {}
    for key, ranks, workers, reader in expected:
        doc_case = cases[key]
        side = 4 if key in ("serial4","small2","small4","forged4","absent4") else 8
        nodes = 1 if side == 4 or ranks == 1 else 2
        require(doc_case["source"] == SOURCE and doc_case["binary"] == BINARY, "Open MPI build")
        require(doc_case["workers"] == workers and doc_case["nodes"] == nodes, "allocation size")
        if key == "serial8":
            require(doc_case["mode"] == "serial" and doc_case["runner"] == doc["inputs"]["case.py"], "serial case")
        else:
            require(doc_case["name"] == key and doc_case["side"] == side, "case identity")
            require(doc_case["runner"] == doc["inputs"]["allocation.py"], "Slurm runner")
            require(doc_case["reader"] == reader, "requested reader")
            stage = {"small2": "prefix", "p8": "prefix", "p96": "prefix",
                     "serial4": "serial", "full96": "full"}.get(key, "resume")
            require(doc_case["stage"] == stage, "checkpoint stage")
            if stage != "resume":
                require(doc_case["before"] is None and doc_case["mode"] == "fresh", "fresh input")
        if key in ("forged4", "absent4"):
            reject(doc_case, native["small2"], key)
            continue
        r = doc_case["ranks"]
        require(len(r) == ranks, "rank count")
        placement(r, nodes, workers)
        offset = 2 if key.startswith(("collective", "old")) or key == "small4" else 0
        stop = 2 if key in ("small2", "p8", "p96") else 16
        expected_trace = refs[side][offset:stop]
        history(r, expected_trace, offset)
        require(doc_case["checkpoint"] == expected_trace[-1][-1], "case endpoint")
        if key != "serial8":
            output = ("small2" if side == 4 else "p8") if stop == 2 else f"serial{side}"
            require(doc_case["size"] == len(native[output]), "output length")
        if offset:
            pending = native["small2" if side == 4 else "p8"]
            require(doc_case["before"] == sha(pending), "pending parent")
            require(doc_case["mode"] == ("old" if reader < 0 else "collective"), "replay mode")
            values = timings(r, reader, pending)
            values["wall"] = doc_case["elapsed_ns"]/1e9
            require(values["restart"] < values["wall"], "elapsed restart")
            measured[key] = values
    return measured


def mpich(doc, native, *, source=SOURCE, runner=DATA / "mpich_case.py.txt"):
    cases = doc["cases"]
    require(len(cases) == 7 and len(set(doc["workflows"].values())) == 7, "independent MPI workflows")
    require(set(doc["workflows"]) == set(cases), "workflow coverage")
    for mode, runs in (("serial",1),("prefix",2),("restart",4),("fault",4)):
        for side in ((4,) if mode == "fault" else (4,8)):
            name = f"{mode}{side}"
            item = cases[name]
            spec = item["case"]
            require((spec["side"], spec["mode"], spec["ranks"]) == (side,mode,runs), "MPICH case")
            require(spec["source"] == source and not spec["wave"], "MPICH source and fixture")
            require(spec["runner"] == sha(runner.read_bytes()), "MPICH runner")
            require(spec["workers"] == (2 if mode == "restart" else 1), "worker count")
            if mode == "fault":
                require(spec["binary"] == doc["fault"] and len(item["faults"]) == 4, "MPICH fault runner")
                for i, rows in enumerate(item["faults"]):
                    require(len(rows) == 12 and len(set(rows)) == 12, "fault tests")
                    require(f"WRITERFAULTS {i} order tick value missing clock rollback retry" in rows and
                            f"INPUTFAULTS {i} vector scalar close opening rollback retry" in rows and
                            f"CURLFAULTS {i} column motion raw rollback retry" in rows and
                            f"FIELDFAULTS {i} close opening gather rollback retry" in rows and
                            f"SIDEFAULTS {i} surface rollback retry" in rows and
                            f"BLOCKFAULTS {i} finite missing rollback retry" in rows and
                            f"TENSORFAULTS {i} finite missing rollback retry common flux" in rows,
                            "per-rank rejection and retry")
                continue
            require(spec["binary"] == doc["binary"] and len(item["ranks"]) == runs, "MPICH build")
            require(sha(native[name]) == item["checkpoint"], "MPICH output")
    for n in (4,8):
        ref = check_files(native, cases, doc["binary"], n, f"prefix{n}")
        history(cases[f"serial{n}"]["ranks"], ref, 0)
        history(cases[f"prefix{n}"]["ranks"], ref[:2], 0)
        resumed = cases[f"restart{n}"]
        require(resumed["case"]["parent"] == ref[1][-1], "MPICH parent")
        require(native[f"restart{n}"] == native[f"serial{n}"], "MPICH final bytes")
        history(resumed["ranks"], ref[2:], 2)
        cost_rows = []
        for i, r in enumerate(resumed["ranks"]):
            fields = [s for s in r["diagnostics"] if s.startswith("RESTART ")]
            cost = [s for s in r["diagnostics"] if s.startswith("COST ")]
            require(len(cost) == 1 and len(fields) == 1, "MPICH phase rows")
            cost_rows.append(dict(timing=fields, cost=cost[0]))
        timings(cost_rows, 3, native[f"prefix{n}"])


def load(path, meta):
    with zipfile.ZipFile(path) as z:
        native = {s[:-4]:z.read(s) for s in z.namelist() if s.endswith(".bin")}
        require(len(z.namelist()) == len(native) + 1 and z.testzip() is None, "archive inventory")
        return json.loads(z.read(meta)), native


def summary(measured):
    out = {}
    for ranks in (8,96):
        for method in ("old","collective"):
            trials = [measured[f"{method}{ranks}-{i}"] for i in (1,2,3)]
            mid = {k:median(t[k] for t in trials) for k in ("wall","restart","traffic","peak")}
            mid["phases"] = list(map(median, zip(*(v["phases"] for v in trials))))
            if method == "collective":
                reference = out[f"old{ranks}"]
                mid["faster"] = all(mid[x] < reference[x] for x in ("restart", "wall"))
            out[f"{method}{ranks}"] = mid
    return out


def tables(measured):
    mid = summary(measured)
    yield "| Resume ranks × workers | Replay | Pair 1 (s) | Pair 2 (s) | Pair 3 (s) | Median wall (s) | Median restart (s) | Peak MiB | Received MiB |"
    yield "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"
    for r, workers in ((8,2),(96,1)):
        for mode, title in (("old","Serial on each rank"),("collective","Distributed")):
            key = f"{mode}{r}"
            row = mid[key]
            walls = " | ".join(f"{measured[key + '-' + str(i)]['wall']:.3f}" for i in range(1,4))
            yield (f"| {r} × {workers} | {title} | {walls} | {row['wall']:.3f} | {row['restart']:.3f} | "
                   f"{row['peak']:.1f} | {row['traffic']/2**20:.2f} |")
    yield ""
    yield "| Resume ranks | Read (s) | Parent (s) | Setup (s) | Replay (s) | Verify (s) |"
    yield "| ---: | ---: | ---: | ---: | ---: | ---: |"
    for r in (8,96):
        phases = mid[f"collective{r}"]["phases"]
        yield f"| {r} | " + " | ".join(f"{t:.5f}" for t in phases) + " |"


def verify():
    records = openmpi(*load(DATA / "openmpi.zip", "slurm.json"))
    mpich(*load(DATA / "mpich.zip", "reana.json"))
    return records


if __name__ == "__main__":
    print(*tables(verify()), sep="\n")
