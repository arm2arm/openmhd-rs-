"""Recompute the changing-contact PM comparison from independent trial logs."""

import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path


H = 1 / 256
MODES = ("off", "equal", "mixed", "reject", "late")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(s):
    return hashlib.sha256(s).hexdigest()


def read(mode, log):
    rows = {k: [] for k in ["HISTORY", "WINDOW", "CELL", "DM", "ROLLBACK", "RESTART",
                            "START", "CONTACT", "END", "UNCHANGED"]}
    sizes = dict(START=19, CONTACT=19, END=19, HISTORY=9, WINDOW=11, CELL=16, DM=7)
    for line in log.splitlines():
        if re.fullmatch(r"at [0-9]+ births=[0-9]+ deaths=[0-9]+", line):
            continue
        tag, *x = line.translate(str.maketrans("[],", "   ")).split()
        require(tag in rows, f"{mode} has unknown row {tag}")
        if tag in sizes:
            x = list(map(float, x))
            require(len(x) == sizes[tag] and all(map(math.isfinite, x)), tag)
        rows[tag].append(x)
    require(len(rows["START"]) == 1 and rows["START"][0][:3] == [0, 27, 64], "start")
    history = rows["HISTORY"]
    require([r[0] for r in history] == [8, 9, 10], "three levels")
    for level, steps, births, deaths, mixed, contacts, commits, replay, gcl in history:
        require(all(v.is_integer() for v in [steps, births, deaths, mixed, contacts, commits]),
                "nonintegral counts")
        require(steps >= 2 ** level and min(births, deaths) > 0, "missing event")
        if mode == "equal":
            require(mixed == contacts == 0 and commits == steps * 27, "equal clocks")
        else:
            require(mixed > 0 and 0 < contacts <= births + deaths and 0 < commits < steps * 27,
                    "missing local gas or contacts")
        require(0 <= replay <= 1e-10 and 0 <= gcl <= 1e-12, "gas replay or volume")
    if mode in ("reject", "late"):
        calls = "1" if mode == "reject" else "2"
        require(rows["ROLLBACK"] == [[mode, calls, "1"]] and rows["UNCHANGED"] == [[]],
                "unexpected rejection")
        require(not any(rows[k] for k in ("WINDOW", "CELL", "DM", "RESTART", "CONTACT", "END")),
                "failed trial published")
        return rows
    require(not rows["ROLLBACK"] and not rows["UNCHANGED"], "accepted trial missing")
    windows = rows["WINDOW"]
    require(len(windows) == 3 and windows[1] == windows[2], "restart work")
    require(len(rows["RESTART"]) == 1 and len(rows["RESTART"][0]) == 32
            and all(re.fullmatch("[0-9a-f]{2}", x) for x in rows["RESTART"][0]), "digest")
    for i, (a, b) in enumerate([("START", "CONTACT"), ("CONTACT", "END")]):
        require(len(rows[b]) == 1 and rows[b][0][:3] == [(i + 1) * H, 27, 64], b)
        p, q = rows[a][0], rows[b][0]
        require(p[15] > 0 and q[15] > 0, "pressure")
        w = windows[i]
        require(w[:3] == [i, 2, 1 - i], "force evaluations and event reviews")
        require((w[3:6] == [0, 0, 0]) if mode == "off" else min(w[3:5]) > 0, "force")
        require(max(map(abs, w[6:])) <= 1e-10, "internal budget")
        for j in range(5):
            residual = (q[3+j] - p[3+j]) + (q[8+j] - p[8+j]) - (w[5] if j == 4 else 0)
            require(abs(residual) <= 1e-10, "snapshot mass, momentum or work")
        require(max(abs(q[j]-p[j]) for j in (3, 8)) <= 1e-10, "species mass")
    for key, n in (("CELL", 27), ("DM", 64)):
        require([r[0] for r in rows[key]] == list(range(n)), "owner order")
    require(min(r[1] for r in rows["CELL"]) > 0, "gas mass")
    if mode == "off":
        for i, r in enumerate(rows["DM"]):
            p = [(j + 0.25)/4 for j in (i % 4, i//4 % 4, i//16)]
            require(all(abs(a - (x - 0.04 * math.sin(math.tau * x))) <= 1e-14
                        for a, x in zip(r[1:4], p)) and r[4:] == [0, 0, 0], "free particles")
    return rows


def compare(logs):
    require(set(logs) == set(MODES), "mode set")
    data = {mode: read(mode, logs[mode]) for mode in MODES}
    s = data["mixed"]
    require(all(t["START"] == s["START"] for t in data.values()), "different parents")

    def diff(mode, key, start, end):
        return max(abs(x-y) for a, b in zip(s[key], data[mode][key])
                   for x, y in zip(a[start:end], b[start:end]))

    gas = diff("equal", "CELL", 1, 13)
    dm = diff("equal", "DM", 1, 7)
    gas_signal = diff("off", "CELL", 2, 5)
    dm_signal = diff("off", "DM", 4, 7)
    require(gas <= 1e-4 and dm <= 1e-6, "equal versus mixed clocks")
    require(min(gas_signal, dm_signal) > 1e-10, "gravity signal")

    def energy(r):
        return r[0][7] + r[0][12] + r[0][14]

    return dict(gas_max=gas, dm_max=dm, gas_signal=gas_signal, dm_signal=dm_signal,
                energy_drift=energy(s["END"])-energy(s["START"]),
                max_abs_divergence=[max(abs(r[i]) for r in s["CELL"]) for i in (13, 14, 15)],
                max_work_residual=max(abs(w[-1]) for w in s["WINDOW"]),
                max_mass_momentum=max(abs(x) for w in s["WINDOW"] for x in w[6:10]),
                gas_replay=max(r[7] for r in s["HISTORY"]),
                finest=s["HISTORY"][2][:7], restart="".join(s["RESTART"][0]))


def verify(folder):
    record = json.loads((folder / "checks.json").read_bytes())
    payload = (folder / "traces.json.gz").read_bytes()
    require(digest(payload) == record["sha256"], "archive digest")
    require(re.fullmatch("[a-f0-9]{40}", record["source"]) and
            folder.name == record["source"][:10], "source revision")
    logs = json.loads(gzip.decompress(payload))
    require(set(logs) == set(record["results"]) == {"newton", "reana"}, "platform set")
    meta = record["provenance"]
    require(meta["newton"]["build"]["tests"] == [7, 0, 0], "release tests")
    require(meta["newton"]["suite"]["tests"] == [878, 0, 10], "workspace")
    require(meta["reana"]["build"]["tests"] == [5, 0, 0], "REANA preflight")
    require(meta["reana"]["mpi"]["tests"] == [25, 0, 0], "standalone MPI")
    require(meta["reana"]["restart"]["tests"] == [1, 0, 0], "debug restart")
    names = {f"{box}_h{n}" for box in ("periodic", "bounded")
             for n in (128, 256, 512, 1024)}
    names.update({"rigid_4_cubed_multiple_wraps", "rigid_8_cubed_multiple_wraps"})
    require(set(meta["reana"]["geometry"]) == names, "release geometry coverage")
    report = (folder / "partition.json").read_bytes()
    receipt = meta["reana"]["partition"]
    require(digest(report) == receipt["answer_sha256"], "PM audit digest")
    require(digest(Path(__file__).with_name("pm_work.py").read_bytes()) ==
            receipt["script_sha256"], "PM audit code")
    for platform, traces in logs.items():
        for mode, log in traces.items():
            trial = meta[platform]["trials"][mode]
            require(trial["status"] == 0 and digest(log.encode()) == trial["sha256"],
                    "trial receipt")
        result = compare(traces)
        require(result == record["results"][platform], "trace mismatch")
        partition = json.loads(report)[platform]
        for mode in ("mixed", "equal", "off"):
            rows = read(mode, traces[mode])
            entry = partition[mode]
            require(0 <= entry["potential_mismatch"] < 1e-11, "independent potential")
            a, b = rows["START"][0], rows["END"][0]
            for k in (0, 1):
                change = sum(b[j] - a[j] for j in (7, 12, 13+k))
                require(abs(entry["total"][k] - change) < 1e-11, "energy drift")
                require(abs(entry["gas_defect"][k] + entry["dm_defect"][k] - change)
                        < 1e-11, "partition residual")
        print(platform, json.dumps(result, sort_keys=True))
    for mode in MODES:
        a, b = (read(mode, logs[k][mode]) for k in ("newton", "reana"))
        require([r[:7] for r in a["HISTORY"]] == [r[:7] for r in b["HISTORY"]],
                "cross-platform clock counts")
        for field in ("CELL", "DM"):
            require(all(abs(x - y) <= 1e-8 for u, v in zip(a[field], b[field])
                        for x, y in zip(u, v)), "cross-platform states")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
