"""Run one predeclared small MPICH experiment, with all reduction on REANA."""
import json
import math
from pathlib import Path
import re
import struct
import subprocess as sp

from baseline import N, OUTPUT, STATE, digest, profiles
from audit import audit, check, require, rows

END = 0.010101
ETA = 6e-14
DEPTH = 8
WIND = (0.25, 1.e8)
SEED = 1.e-12
GUARDS = {
    "omit": "different distributed checkpoint settings",
    "seed": "different distributed checkpoint settings",
    "clock": "different distributed checkpoint settings",
    "damage": "invalid stellar checkpoint",
    "history": "invalid MPI source history",
}


def matrix():
    for ranks in (1, 2, 3):
        yield f"live-{ranks}", ranks, "direct", SEED, 2, 0
    for name, mode in (("dark", 1), ("shared", 0)):
        for ranks in (1, 3):
            yield f"{name}-{ranks}", ranks, "direct", SEED, mode, 0
    for name, seed in (("zero", 0.), ("hydro", None)):
        for ranks in (1, 3):
            yield f"{name}-{ranks}", ranks, "direct", seed, 2, 0
    for first, last in ((1, 1), (2, 3)):
        yield f"resume-{first}-{last}", last, "restart", SEED, 2, first
    yield "resume-zero", 3, "restart", 0., 2, 2
    for action in GUARDS:
        yield "reject-"+action, 3, action, SEED, 2, 2


def arguments(ranks, mode, seed, end):
    cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
           "./fixture", "--mpi-profile-counted", "stars-zero-uv", "--dense", "16",
           str(end), "1", str(OUTPUT), "0.678", "1e-12", "17",
           "--wind-fraction", "0.25", "--wind-loading", "1e8",
           "--k08-bh", "0.0101", "4095", "245", "--source-stops", "0.0101,0.010101"]
    if mode:
        cmd.extend(["--particle-blocks" if mode == 2 else "--dark-blocks", str(ETA), str(DEPTH)])
    if seed is not None:
        cmd.extend(["--magnetic-seed", str(seed)])
    return cmd


def schedules(text, mode):
    if mode == 2:
        matches = re.findall(
            r"particle-blocks step=(\d+) a=(\S+) dark=(\[.*?\]) stars=(\[.*?\]) "
            r"hole=(None|Some\(\d+\)) kicks=(\[.*?\]) drifts=(\d+)", text)
    else:
        matches = [(s, a, dm, "[]", "None", kicks, dt) for s, a, dm, kicks, dt in re.findall(
            r"dark-blocks step=(\d+) a=(\S+) bins=(\[.*?\]) kicks=(\[.*?\]) drifts=(\d+)", text)]
    result = []
    for s, a, dark, stars, hole, kicks, count in matches:
        i = int(s)
        dm, live, pairs = map(json.loads, (dark, stars, kicks))
        require(i in (1, 2) and float(a) == (0.0101 if i == 1 else END), "gravity endpoint")
        require(sum(dm) == N and len(dm) == len(pairs) and int(count) == 1 << (len(dm)-1),
                "dark coverage and dyadic intervals")
        if mode == 2:
            require(len(live) == len(dm) and sum(live) == (i-1)*N, "opening stellar count")
            require((hole == "None") == (i == 1), "opening hole")
        result.append(dict(step=i, dark=dm, stars=live, hole=hole, kicks=pairs, drifts=int(count)))
    return result


def measure(data, ranks, mode, seed):
    magnetic = None if seed is None else (seed, mode, ETA if mode else 0., DEPTH if mode else 0)
    report, sources, holes, births = audit(
        data, ranks, N, 1.e-12, 0.01, END, sink=True, dense=True,
        particle_eta=ETA if mode == 2 else None, wind=WIND, magnetic=magnetic)
    require(report["steps"] == 2 and report["stars"] > 0, "live evolution")
    require(data["restart.bin"] == data[f"a-{END}.bin"], "final snapshot")
    winds = rows(data["winds.tsv"])
    require(len(winds) == 2 and winds[-1]["events"] > 0, "active winds")
    for w in winds:
        check(w["earned_J"], w["pending_J"] + w["spent_J"], "wind balance")
    require(tuple(winds[-1][k] for k in ("events", "earned_J", "pending_J", "spent_J",
                                        "launched_kg")) == tuple(report["wind"][:5]), "wind ledger")
    history = []
    for line in data["history.tsv"].decode().splitlines():
        v = line.split("\t")
        require(len(v) == (13 if seed is None else 26), "history width")
        for i, x in enumerate(v):
            if seed == 0. and i in (17, 18):
                require(x == "NaN", "undefined divergence")
            else:
                require(math.isfinite(float(x)), "nonfinite sample")
        del v[12]  # wall clock
        history.append(v)
    require([int(v[1]) for v in history] == [0, 1, 2], "box sampling")
    if seed is not None:
        final = data[f"b-{END}.bin"]
        require(len(final) == 24*N, "field size")
        field = [math.hypot(*row) for row in struct.iter_unpack("<3d", final)]
        require(all(map(math.isfinite, field)), "field samples")
        require(math.isclose(float(history[-1][15]), max(field), rel_tol=1.e-8), "peak field")
        if seed:
            require(max(field) > 0. and report["field_energy"] > 0. and report["peak_potential"] > 0.,
                    "live field")
            require(math.isclose(float(history[-1][19]), report["field_energy"], rel_tol=1.e-8),
                    "field energy")
        else:
            require(max(field) == 0., "zero field")
        report["hashes"]["comoving"] = digest(final)
    report.update(history=history, sources=sources, holes=holes, winds=winds,
                  births_sha256=digest(json.dumps(births, sort_keys=True).encode()),
                  checkpoint_sha256=digest(data["restart.bin"]))
    return report


def run(plan, env):
    action, ranks, seed, mode = (plan[k] for k in ("action", "ranks", "seed", "mode"))
    first = plan["first"]
    calls, bins = [], []
    require((plan["case"], ranks, action, seed, mode, first) in matrix(), "unregistered configuration")
    OUTPUT.mkdir()
    log = Path("log")

    def invoke(owners, clock, value, end, error=None):
        cmd = arguments(owners, clock, value, end)
        p = sp.run(cmd, capture_output=True, env=env, timeout=600)
        text = (p.stdout + p.stderr).decode(errors="replace")
        with log.open("a") as out:
            out.write(json.dumps(cmd) + "\n" + text)
        print(text[-650:], flush=True)
        record = dict(command=cmd, exit=p.returncode, log=digest(text.encode()))
        if error is not None:
            require(p.returncode and error in text, "missing refusal "+error)
            record["rejection"] = error
        else:
            require(p.returncode == 0 and "COMPLETE" in text, "incomplete MPI case")
            record["profiles"] = profiles(text, owners, False)
            if value is not None:
                for rank in record["profiles"]:
                    require(rank["layouts"] and "field fits" in rank["phases"], "field activity")
                    for n, own, gas, ring in rank["layouts"]:
                        require(n == N and own <= gas <= n and own <= ring <= n, "local field sizes")
            bins.extend(schedules(text, clock))
        calls.append(record)

    if first:
        invoke(first, mode, seed, 0.0101)
    if action in GUARDS:
        if action == "damage":
            payload = bytearray(STATE.read_bytes())
            payload[-48] ^= 1
            STATE.write_bytes(payload)
        if action == "history":
            path = OUTPUT/"history.tsv"
            line, last = path.read_text().splitlines()
            v = last.split("\t")
            v[16] = "1.00000000e0"
            path.write_text(line+"\n"+"\t".join(v)+"\n")

        def contents():
            return {p.name: digest(p.read_bytes()) for p in OUTPUT.iterdir()}

        before = contents()
        invoke(ranks, 1 if action == "clock" else mode,
               {"omit": None, "seed": 0.}.get(action, seed), END, GUARDS[action])
        require(before == contents(), "changed rejected checkpoint or history")
        result = dict(rejected=action, unchanged=True, checkpoint=before["restart.bin"])
    else:
        invoke(ranks, mode, seed, END)
        require([b["step"] for b in bins] == ([1, 2] if mode else []), "block schedule")
        if mode == 2:
            require(sum(v > 0 for v in bins[-1]["dark"]) > 1, "inactive subcycling")
        result = measure({p.name: p.read_bytes() for p in OUTPUT.iterdir()}, ranks, mode, seed)
    result["clock"] = bins
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("physical.bin").write_bytes(raw)
    return dict(calls=calls, physical=digest(raw))
