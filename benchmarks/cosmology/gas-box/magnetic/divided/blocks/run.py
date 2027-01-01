"""REANA worker for one distributed-field dark clock trial.

Stage the frozen ../run.py as baseline.py. Its catalogue, profiles and
undivided checkpoint checks are shared with the earlier experiment.
"""
import json
import math
from pathlib import Path
import re
import struct
import subprocess as sp

from baseline import (N, END, OUTPUT, STATE, FIELD, archive, catalogue, digest,
                      numbers, profiles, require)

SPLIT = "gas-magnetic-mpi-blocks"
SHARED = "gas-magnetic-mpi"
CONTROL = "gas-magnetic"
REPORT = re.compile(r"^dark-blocks step=(\d+) a=(\S+) bins=(\[.*?\]) kicks=(\[.*?\]) drifts=(\d+)$")


def displaced(path):
    original = path.with_suffix(".original")
    catalogue(original)
    with original.open() as src, path.open("w", buffering=2**20) as dst:
        dst.write(next(src))
        for line in src:
            number, mass, x, rest = line.split(",", 3)
            x = float(x)
            dst.write(f"{number},{mass},{x - .25 * math.sin(math.tau*x/50)},{rest}")
    original.unlink()


def clocks(text):
    rows = []
    for line in text.splitlines():
        if line.startswith("dark-blocks "):
            step, a, population, kicks, intervals = REPORT.fullmatch(line).groups()
            bins, pairs = json.loads(population), json.loads(kicks)
            require(sum(bins) == N and len(bins) == len(pairs) <= 9, "clock coverage")
            require(int(intervals) == 1 << (len(bins)-1), "dyadic drift count")
            require(all(isinstance(n, int) and n >= 0 for n in bins+pairs), "clock counts")
            rows.append(dict(step=int(step), a=float(a), bins=bins,
                             kicks=pairs, drifts=int(intervals)))
    return rows


def divided_archive(seed, shared):
    state, field = STATE.read_bytes(), FIELD.read_bytes()
    b = (OUTPUT/f"b-{END:.4f}.bin").read_bytes()
    require(digest(state) == field[8:40].hex(), "checkpoint binding")
    require(digest(field[:-32]) == field[-32:].hex(), "field digest")
    require(field[:8] == (b"FMPI0001" if shared else b"FMPI0002"), "field version")
    require(len(field) == 200+104*N+32, "field size")
    native = numbers(state, 6+23*N)
    require(native[0] == END and native[4:6] == (N, N), "native epoch")
    thermal = []
    for off in range(6, 6+16*N, 16):
        q = native[off:off+16]
        require(q[3] > 0 and q[15] > 0, "positive gas mass and volume")
        thermal.append(q[7] - sum(x*x for x in q[4:7])/(2*q[3]))
    require(min(thermal) > 0, "positive thermal energy")
    require(len(b) == 24*N, "field size")
    linear, = struct.unpack_from("<Q", field, 72)
    ledger = [float(linear), *numbers(field[80:144])]
    rows = list(struct.iter_unpack("<9d", field[200:200+72*N]))
    require([row[0] for row in rows] == list(range(N)), "stable labels before first sort")
    potential = [v for row in rows for v in row[1:4]]
    heat = [row[4] for row in rows]
    require(all(map(math.isfinite, numbers(field[80:192]+field[200:-32]))), "finite companion")
    if seed:
        require(any(numbers(b)) and sum(heat)>0 and any(potential), "field evolution")
    else:
        require(not any(numbers(b)) and not any(potential+heat+ledger), "zero control")
    history = []
    for line in (OUTPUT/"history.tsv").read_text().splitlines():
        row = list(map(float, line.split()))
        require(len(row) == 26, "history width")
        del row[12]  # remove wall time from the physical comparisons
        if not seed:
            require(all(map(math.isnan, row[16:18])), "zero-field divergence undefined")
            row[16:18] = [0., 0.]
        require(all(map(math.isfinite, row)), "history numbers")
        history.append(row)
    require(len(history) >= 2, "short history")
    magnetic = struct.pack(f"<{9+4*N}d", *(ledger+potential+heat))
    combined = state+b+magnetic
    require(all(map(math.isfinite, numbers(combined))), "finite physical records")
    Path("physical.bin").write_bytes(combined)
    return dict(native=digest(state), comoving=digest(b), physical=digest(combined),
                field=digest(field), magnetic=digest(magnetic), linear=linear, steps=native[1],
                min_thermal=min(thermal), energy=sum(heat), history=history, labels=N)


def inventory():
    return {str(p.relative_to(OUTPUT)): digest(p.read_bytes()) if p.is_file() else None
            for p in OUTPUT.rglob("*")}


def run(plan, env):
    action, ranks, seed = plan["action"], plan["ranks"], plan["seed"]
    path = Path("cold.csv")
    displaced(path)
    calls = []

    def invoke(owners, hours, kind=SPLIT, eta="0.0001", depth="8", failure=None):
        flags = [] if kind == SHARED else [eta, depth]
        if kind == CONTROL:
            flags.insert(0, "--dark-blocks")
        cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(owners),
               "./fixture", "--mpi-profile-counted", kind, str(path), "8", str(END),
               str(hours), str(OUTPUT), str(seed), *flags]
        process = sp.run(cmd, env=env, capture_output=True, timeout=600)
        text = (process.stdout+process.stderr).decode(errors="replace")
        with Path("log").open("a") as out:
            out.write(text)
        print(text[-650:], flush=True)
        record = dict(ranks=owners, exit=process.returncode, output=digest(text.encode()),
                      mode=kind, flags=flags)
        if failure is not None:
            require(process.returncode and failure in text, "missing rejection "+failure)
            record["rejection"] = failure
        else:
            mark = "COMPLETE" if hours else "STOPPED"
            require(process.returncode == 0 and mark in text, mark)
            record["profiles"] = profiles(text, owners, kind != CONTROL)
            record["clock"] = clocks(process.stdout.decode())
            require(bool(record["clock"]) == (kind != SHARED), "gravity mode")
        calls.append(record)

    if action in ("reference", "direct"):
        invoke(ranks, 1, CONTROL if action == "reference" else SPLIT)
    elif action == "shared":
        invoke(ranks, 1, SHARED)
    elif action == "coarse":
        invoke(ranks, 1, SPLIT, "1", "0")
    else:
        invoke(plan["first"], 0)
        require(numbers(STATE.read_bytes()[:16])[1] == 1, "first step boundary")
        if action == "restart":
            invoke(ranks, 1)
        else:
            errors = {"damage": "damaged or stale magnetic checkpoint",
                      "forged": "incompatible magnetic companion",
                      "eta": "this run began with", "depth": "this run began with",
                      "shared-clock": "this run began with"}
            if action == "forged":
                (OUTPUT/"motion.txt").write_text(f"{SPLIT} dark-blocks-v1 0.0002 8\n")
            if action == "damage":
                data = bytearray(FIELD.read_bytes())
                data[209] ^= 1
                FIELD.write_bytes(data)
            before = inventory()
            invoke(ranks, 1, SHARED if action == "shared-clock" else SPLIT,
                   "0.0002" if action in ("eta", "forged") else "0.0001",
                   "7" if action == "depth" else "8", errors[action])
            require(before == inventory(), "rejection changed the directory")
            Path("physical.bin").write_bytes(b"rejected")
            return dict(calls=calls, rejected=action, unchanged=True)

    require(min(numbers(STATE.read_bytes())[6+16*N::7]) > 0, "positive dark mass")
    data = (archive(False, seed) if action == "reference"
            else divided_archive(seed, action == "shared"))
    steps = [step for call in calls for step in call["clock"]]
    if action != "shared":
        require([s["step"] for s in steps] == list(range(1, int(data["steps"])+1)), "clock order")
        require(steps[-1]["a"] == END, "clock endpoint")
    return dict(calls=calls, clock=steps, **data)
