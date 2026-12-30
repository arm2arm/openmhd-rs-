"""One independent traced block-step replay on REANA and its sparse audit."""
import csv
import gzip
from itertools import groupby
import json
import math
from pathlib import Path
import subprocess

from packet import SIZE, digest, require, restore

NATIVE = ("configuration.txt", "block_timesteps.csv", "snapshots.csv",
          "particles-0000.csv", "particles-0001.csv")
SMALL = (*NATIVE[:3], "block_trace.csv", "block_impulses.csv")
FIELDS = ("x0", "q0", "g0", "pm0", "q_open", "q_close", "x1", "q1", "g1", "pm1")


def clock(data, plan):
    rows = csv.DictReader(data["block_timesteps.csv"].splitlines())
    previous = plan["start"]
    cap = float(plan["command"][-3])
    steps = []
    for n, (step, members) in enumerate(groupby(rows, lambda r: int(r["step"])), 1):
        block = list(members)
        end = float(block[0]["scale_end"])
        require(step == n and previous < end <= plan["end"]
                and abs(math.log(end) - min(math.log(previous)+cap, math.log(plan["end"]))) < 1e-14,
                "step clipping")
        require(0 < len(block) <= 13 and sum(int(r["particles"]) for r in block) == SIZE
                and all(int(r["bin"]) == k and float(r["scale_start"]) == previous
                        and float(r["scale_end"]) == end and int(r["mesh_evaluations"]) == 1 + (n == 1)
                        and int(r["finest_intervals"]) == 2**(len(block)-1)
                        for k, r in enumerate(block)), "clock inventory")
        if plan["clock"]:
            require(n == 1 and block == [dict(r, step="1", mesh_evaluations="2")
                                         for r in plan["clock"]], "registered next step")
        steps.append((previous, end, len(block)))
        previous = end
    require(previous == plan["end"], "missed end")
    return steps


def assigned(start, end, g, eta):
    norm = math.hypot(*g)
    if norm == 0:
        return 0
    hubble = 100. * math.sqrt(.308/end**3 + .692)
    limit = hubble * math.sqrt(2 * eta * .02 * start**3 / norm)
    return max(0, math.ceil(math.log2((math.log(end) - math.log(start)) / limit)))


def vector(row, field):
    return [float(row[f"{field}_{axis}"]) for axis in "xyz"]


def read_trace(data, plan):
    steps = clock(data, plan)
    ids = plan["selected"]
    eta = float(plan["command"][6])
    trace = csv.DictReader(data["block_trace.csv"].splitlines())
    kicks = csv.DictReader(data["block_impulses.csv"].splitlines())
    result = {i: [] for i in ids}
    for n, (start, end, bins) in enumerate(steps, 1):
        for i in ids:
            row = next(trace)
            b = int(row["bin"])
            values = {k: vector(row, k) for k in FIELDS}
            require((int(row["step"]), int(row["id"]), float(row["scale_start"]),
                     float(row["scale_end"])) == (n, i, start, end), "order or epoch")
            require(b < bins and b == assigned(start, end, values["g0"], eta)
                    and all(math.isfinite(x) for v in values.values() for x in v), "bin or state")
            if n > 1:
                last = result[i][-1]
                require(all(last[k+"1"] == values[k+"0"] for k in ("x", "q", "pm", "g")),
                        "broken endpoint")
            dq = []
            for j in range(bins):
                record = next(kicks)
                impulse = [float(record["dq"+a]) for a in "xyz"]
                require([int(record[k]) for k in ("step", "id", "pair_bin")] == [n, i, j]
                        and all(map(math.isfinite, impulse)) and (j >= b or not any(impulse)),
                        "pair clock")
                dq.append(impulse)
            opening, closing = values["q_open"], values["q_close"]
            scale = max(1., math.hypot(*opening), math.hypot(*closing),
                        sum(math.hypot(*v) for v in dq))
            total = [math.fsum(axis) for axis in zip(*dq)]
            residual = math.dist(total, [c-o for o, c in zip(opening, closing)]) / scale
            require(residual <= 1.e-11, "impulse closure")
            result[i].append(dict(values, start=start, end=end, bin=b, short=dq, residual=residual))
    require(next(trace, None) is None and next(kicks, None) is None, "additional trace records")
    return result


def compare_native(data, plan):
    from adaptive_run import snapshot
    rows = read_trace(data, plan)
    for k, epoch in enumerate((plan["start"], plan["end"])):
        path = Path("native") / f"particles-{k:04}.csv"
        with path.open() as stream:
            roster, momentum, norm = snapshot(stream, epoch)
        if not k:
            original, initial, scale = roster, momentum, norm
        require(roster == original and scale > 0, "ID or mass change")
        with path.open() as stream:
            selected = {i: line for i, line in enumerate(stream) if i in rows}
        for i, history in rows.items():
            state = history[0 if not k else -1]
            fields = selected[i].split(",")
            require(int(fields[0]) == i and list(map(float, fields[2:5])) == state[f"x{k}"]
                    and list(map(float, fields[8:])) == state[f"q{k}"], "native state mismatch")
    error = math.dist(initial, momentum)/scale
    require(error < 1.e-10, "net canonical momentum drift")
    return error


def run(plan):
    packed = Path("packed.bin").read_bytes()
    require(digest(packed) == plan["packed"], "transport input")
    raw = restore(packed, plan["start"])
    require(digest(raw) == plan["initial"], "native input")
    Path("initial.csv").write_bytes(raw)
    Path("epochs").write_text(str(plan["end"]) + "\n")
    subprocess.run(plan["command"], timeout=900, check=True)
    folder = Path("native")
    files = {f: digest((folder/f).read_bytes()) for f in NATIVE}
    require(plan["originals"].items() <= files.items(), "original file hashes")
    data = {f: (folder/f).read_text() for f in SMALL}
    error = compare_native(data, plan)
    output = gzip.compress(json.dumps(data, sort_keys=True).encode(), compresslevel=6, mtime=0)
    Path("trace.json.gz").write_bytes(output)
    print(json.dumps(dict(key=plan["key"], binary=digest(Path("solver").read_bytes()),
                          files=files, trace=digest(output), momentum_error=error), sort_keys=True))


if __name__ == "__main__":
    run(json.loads(Path("plan.json").read_bytes()))
