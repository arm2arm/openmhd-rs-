"""Run one case of MPI.md on a Linux worker with the verified MPI example."""
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import subprocess as sp
import sys

N = 16**3
END = 0.0162
OUTPUT = Path("box")
STATE = OUTPUT/"restart.bin"
FIELD = OUTPUT/"restart.field"


def digest(buf):
    return sha256(buf).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def catalogue(path):
    side = 128
    mass = 3*.308*100**2/(8*math.pi*43.0187083681447)*(50/side)**3
    x = [(k+.5)*50/side for k in range(side)]
    v = [math.sin(math.tau*coord/50) for coord in x]
    w = [math.cos(math.tau*coord/50) for coord in x]
    with path.open("w", buffering=2**20) as f:
        print("id,mass,x,y,z,u,v,w", file=f)
        serial = 0
        for i in range(side):
            for j in range(side):
                start = f"{mass},{x[i]},{x[j]},"
                end = f",{3*v[i]}\n"
                for k in range(side):
                    serial += 1
                    f.write(f"{serial},{start}{x[k]},{8*v[j]},{4*w[k]}{end}")


def profiles(text, ranks, divided):
    stats = []
    lines = text.splitlines()
    for r in range(ranks):
        def read(token):
            return [row.split()[2:] for row in lines if row.startswith(f"{token} {r} ")]
        peak, = read("MPI_PEAK")
        team, = read("MPI_TEAM")
        require(team == ["1"], "one worker thread per rank")
        phases = {" ".join(row[7:]): list(map(int, row[:7])) for row in read("MPI_PHASE")}
        require("all" in phases, "driver profile")
        support = [list(map(int, row)) for row in read("MPI_FIELD")]
        if divided:
            require(support and "magnetic step" in phases, "missing field profile")
            for total, owned, gas, ring in support:
                require(total == N and owned <= gas <= total and owned <= ring <= total, "storage")
        stats.append(dict(rank=r, peak_bytes=int(peak[0]), phases=phases,
                          layouts=sorted({tuple(row) for row in support})))
    for phase in ("all", "magnetic step", "field fits", "field forces"):
        rows = [s["phases"][phase] for s in stats if phase in s["phases"]]
        if rows:
            require(len(rows) == ranks and sum(r[4] for r in rows) == sum(r[5] for r in rows),
                    phase+" exchange")
    return stats


def numbers(data, count=None):
    if count is not None:
        require(len(data) == 8*count, "record count")
    return struct.unpack("<"+"d"*(len(data)//8), data)


def archive(divided, seed):
    state = STATE.read_bytes()
    field = FIELD.read_bytes()
    b = (OUTPUT/f"b-{END:.4f}.bin").read_bytes()
    require(digest(state) == field[8:40].hex(), "checkpoint binding")
    require(digest(field[:-32]) == field[-32:].hex(), "field digest")
    native = numbers(state, 6+23*N)
    require(native[0] == END and native[4:6] == (N, N), "native epoch")
    require(all(map(math.isfinite, native)), "native numbers")
    minimum = float("inf")
    for off in range(6, 6+16*N, 16):
        q = native[off:off+16]
        require(q[3] > 0 and q[15] > 0, "positive gas mass and volume")
        minimum = min(minimum, q[7] - sum(x*x for x in q[4:7])/(2*q[3]))
    require(minimum > 0, "positive internal energy")
    if divided:
        require(field[:8] == b"FMPI0001", "field format")
        require(len(field) == 200+104*N+32, "field size")
        linear, = struct.unpack_from("<Q", field, 72)
        x,y,z,work,grown,growth,given,taken = numbers(field[80:144])
        rows = list(struct.iter_unpack("<9d", field[200:200+72*N]))
        require([row[0] for row in rows] == list(range(N)), "stable unsorted IDs")
        potential = [v for row in rows for v in row[1:4]]
        heat = [row[4] for row in rows]
    else:
        linear, = struct.unpack_from("<Q", field, 40)
        if seed:
            require(field[:8] == b"carryA06", "mean format")
            work,given,taken,growth,careful,damped,force,hot,x,y,z,grown = numbers(field[48:144])
            require(careful == damped == force == hot == 1, "mean field options")
            start = 144
        else:
            require(field[:8] == b"carryA05", "zero format")
            work,given,taken,growth,careful,damped = numbers(field[48:96])
            require(careful == damped == 1, "zero field options")
            x=y=z=grown=0.
            start=96
        require(struct.unpack_from("<Q",field,start)[0] == N, "reference cells")
        values = numbers(field[start+8:-32], 4*N)
        potential,heat = list(values[:3*N]),list(values[3*N:])
    require(len(b)==24*N and all(map(math.isfinite,numbers(b))),"cell field")
    rows = (OUTPUT/"history.tsv").read_text().splitlines()
    require(len(rows)>=2, "short history")
    history = []
    for line in rows:
        row = list(map(float,line.split()))
        require(len(row)==26,"history width")
        del row[12]  # elapsed wall seconds
        if not seed:
            require(math.isnan(row[16]) and math.isnan(row[17]),"undefined divergence")
            row[16:18]=[0.,0.]
        require(all(map(math.isfinite,row)), "history numbers")
        history.append(row)
    ledger=[float(linear),x,y,z,work,grown,growth,given,taken]
    require(all(map(math.isfinite, ledger+potential+heat)), "magnetic numbers")
    if not seed:
        require(not any(numbers(b)) and not any(potential+heat+ledger),"zero control")
    else:
        require(any(numbers(b)) and sum(heat)>0 and any(potential),"field evolution")
    magnetic = struct.pack("<"+"d"*(9+4*N),*(ledger+potential+heat))
    combined = state+b+magnetic
    Path("physical.bin").write_bytes(combined)
    return dict(native=digest(state), comoving=digest(b), physical=digest(combined),
                field=digest(field), magnetic=digest(magnetic), linear=linear, steps=native[1],
                min_thermal=minimum, energy=sum(heat), history=history, labels=N if divided else None)


def run(plan, env):
    path=Path("cold.csv")
    action=plan["action"]
    seed=plan["seed"]
    ranks=plan["ranks"]
    divided=action!="reference"
    kind="gas-magnetic-mpi" if divided else "gas-magnetic"
    catalogue(path)
    records=[]
    def invoke(owners, hours, strength, flags=(), failure=None):
        cmd=["mpiexec","-launcher","fork","-iface","lo","-n",str(owners),"./fixture",
             "--mpi-profile-counted",kind,str(path),"8",str(END),str(hours),str(OUTPUT),
             str(strength),*flags]
        process=sp.run(cmd,env=env,capture_output=True,timeout=420)
        text=(process.stdout+process.stderr).decode(errors="replace")
        with Path("log").open("a") as out:
            out.write(text)
        print(text[-480:],flush=True)
        record=dict(ranks=owners,exit=process.returncode,output=digest(text.encode()))
        if failure is not None:
            require(process.returncode and failure in text, "missing rejection "+failure)
            record["rejection"]=failure
        else:
            mark="COMPLETE" if hours else "STOPPED"
            require(process.returncode==0 and mark in text, mark)
            record["profiles"]=profiles(text,owners,divided)
        records.append(record)
    if action in ("reference","direct"):
        invoke(ranks,1,seed)
    else:
        invoke(plan["first"],0,seed)
        require(numbers(STATE.read_bytes()[:16])[1]==1,"first step boundary")
        if action=="restart":
            invoke(ranks,1,seed)
        else:
            messages={"damage":"damaged or stale magnetic checkpoint",
                      "swap":"damaged or stale magnetic checkpoint",
                      "seed":"incompatible magnetic companion",
                      "motion":"this run began with",
                      "clock":"requires MPI and the shared clock"}
            if action=="motion":
                (OUTPUT/"motion.txt").write_text("gas-flow\n")
            if action in ("damage","swap"):
                target=FIELD if action=="damage" else STATE
                data=bytearray(target.read_bytes())
                # Change the last low bit of a potential or a dark velocity.
                data[209 if action=="damage" else -8] ^= 1
                target.write_bytes(data)
            before={p.name:digest(p.read_bytes()) for p in OUTPUT.iterdir() if p.is_file()}
            flags=["--dark-blocks","0.1","2"] if action=="clock" else []
            invoke(ranks,1,2*seed if action=="seed" else seed,flags,messages[action])
            after={p.name:digest(p.read_bytes()) for p in OUTPUT.iterdir() if p.is_file()}
            require(before==after, "rejection changed the checkpoint or history")
            Path("physical.bin").write_bytes(b"rejected")
            return dict(calls=records,rejected=action)
    return dict(calls=records,**archive(divided,seed))
