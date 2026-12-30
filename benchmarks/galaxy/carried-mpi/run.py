"""One independent #561 galaxy case on an MPICH worker."""
from hashlib import sha256
from pathlib import Path
import math
import struct
import subprocess as sp

N = 4096
RECORD = 27 + 22*N + 8*64


def digest(b):
    return sha256(b).hexdigest()


def need(condition, message):
    if not condition:
        raise ValueError(message)


def profile(text, size, action):
    stats = []
    steps = 1 if action in ("stop", "resume") else 2
    for rank in range(size):
        def read(token):
            return [line.split()[2:] for line in text.splitlines()
                    if line.startswith(f"{token} {rank} ")]
        peak, = read("MPI_PEAK")
        need(int(peak[0]) > 0 and read("MPI_TEAM") == [["1"]], "memory or thread count")
        phase = {" ".join(row[7:]): list(map(int,row[:7])) for row in read("MPI_PHASE")}
        layouts = sorted(set(tuple(map(int,row)) for row in read("MPI_FIELD")))
        need(phase["magnetic step"][0] == steps, "step count")
        if action != "reference":
            for label in ("field rollback copy", "field input", "field output",
                          "gas divide", "field divide", "divided galaxy flow",
                          "field unite", "gas unite", "gravity"):
                need(phase[label][0] == steps or
                     (label == "gravity" and phase[label][0] > steps), label)
            own = 1024*(4*(rank+1)//size-4*rank//size)
            need(layouts and all(m == own and n == N and m <= g <= n and m <= h <= n
                                for n,m,g,h in layouts), "missing storage record")
        stats.append(dict(rank=rank, peak_bytes=int(peak[0]), phases=phase, layouts=layouts))
    for label in ("magnetic step", "gas divide", "field divide", "divided galaxy flow",
                  "field unite", "gas unite", "gravity"):
        rows = [s["phases"][label] for s in stats if label in s["phases"]]
        if rows:
            need(len(rows) == size and sum(r[4] for r in rows) == sum(r[5] for r in rows),
                 "unbalanced traffic "+label)
    return stats


def run(plan, env):
    action = plan["action"]
    seed = plan["seed"]
    calls = []

    def invoke(leg, ranks, reject=False):
        cmd = ["mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(ranks),
               "./fixture", leg, str(seed)]
        p = sp.run(cmd, capture_output=True, timeout=220, env=env)
        text = (p.stdout+p.stderr).decode(errors="replace")
        with Path("log").open("a") as out:
            out.write(text)
        print(text[-670:], flush=True)
        need(p.returncode == 0, "galaxy driver exited "+str(p.returncode))
        tag = "REJECT" if reject else "COMPLETE"
        for r in range(ranks):
            need(f"{tag} {r} {leg}" in text.splitlines(), "exit marker")
        call = dict(leg=leg,ranks=ranks,output=digest(text.encode()))
        if not reject:
            call["profiles"] = profile(text,ranks,leg)
            call["epochs"] = [s.split()[1:] for s in text.splitlines() if s.startswith("STATE ")]
        calls.append(call)

    if action in ("restart", "stale", "damage", "different"):
        invoke("stop",plan["first"])
    if action in ("direct", "reference", "restart"):
        invoke("resume" if action=="restart" else action, plan["ranks"])
    else:
        def files():
            return {p.name:digest(p.read_bytes()) for p in Path(".").glob("*.bin")}
        before = files()
        invoke(action,plan["ranks"],True)
        need(files()==before,"rejection changed output")
        Path("physical.bin").write_bytes(b"rejected")
        return dict(calls=calls, rejected=action)
    rows = []
    payload = b""
    for index in (1,2):
        data = Path(f"epoch-{index}.bin").read_bytes()
        numbers = struct.unpack(f"<{RECORD}d",data)
        need(all(map(math.isfinite,numbers)) and numbers[1] == index, "invalid state")
        need(numbers[0] == 1e-4*index, "interval changed")
        rows.append(list(numbers[:27]))
        payload += data
    Path("physical.bin").write_bytes(payload)
    return dict(calls=calls,physical=digest(payload),rows=rows)
