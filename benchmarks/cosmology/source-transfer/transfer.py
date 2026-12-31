"""ST1 isolated source transactions. Run new cases only on REANA."""

import concurrent.futures
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

M = 1e35
N = 12
DT = 1e6 * 365.25 * 86400
CASES = ("dense", "early", "bare", "drift")
KEYS = "m cold heat metals formed evaporated condensed cooled heated locked dm dz du energy".split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def checkpoint(state):
    return encode(["ST1", digest(state), state])


def restore(blob):
    version, fingerprint, state = json.loads(blob)
    require(version == "ST1" and fingerprint == digest(state), "checkpoint")
    require(state["step"] == len(state["history"]), "checkpoint step")
    return state


def norm2(vector):
    return math.fsum(x * x for x in vector)


def field_energy(cell, a):
    return 0.5 * a * cell["volume"] * norm2(cell["b"])


def worker(a, target, step, cells):
    lines = []
    for c in cells:
        values = [c[k] for k in ("id", "m", "cold", "heat", "metals", "volume")]
        lines.append(" ".join(map(str, [*values, *c["p"], c["energy"]])))
    out = subprocess.check_output(
        ["./solver", str(a), str(target), str(step)], text=True,
        input="\n".join(lines), timeout=120,
    ).splitlines()
    constants = list(map(float, out[0].split()))
    rows = []
    for line in out[1:]:
        i, s, *values = line.split()
        require(len(values) == len(KEYS) + 6, "proposal width")
        numbers = list(map(float, values))
        require(all(map(math.isfinite, numbers)), "nonfinite proposal")
        rows.append(dict(zip(KEYS, numbers), id=int(i), step=int(s),
                         p=numbers[-6:-3], v=numbers[-3:]))
    require([r["id"] for r in rows] == [c["id"] for c in cells], "owner mismatch")
    return constants, rows


def initial(case):
    require(case in CASES, "case")
    a, target = (1., 1e-8 * M) if case == "dense" else (0.25, 0.002 * M)
    constants, _ = worker(a, target, 0, [])
    threshold, cloud, sn = constants
    rho = 10 * threshold
    volume = M / rho / a**3
    side = (M / rho)**(1/3)
    heat = M * (0.6 * cloud + 0.004 * sn)
    boost = (300, -200, 100) if case == "drift" else (0, 0, 0)
    guide = (0, 0, 0) if case == "bare" else (30, -40, 20)
    cells = []
    for i in range(N):
        x = [side * (j + 0.5) for j in (i % 3, (i // 3) % 2, i // 6)]
        v = [1000. * (w + b) for w, b in zip((i - 7, 3*i + 4, 5 - 2*i), boost)]
        c = dict(id=i, x=x, m=M, cold=0.6*M, heat=heat, metals=0.001*M,
                 volume=volume, p=[a*M*w for w in v], potential=[0.]*3,
                 b=[a*a * math.sqrt(rho) * w * 1000 for w in guide])
        c["energy"] = a*a * (heat + 0.5*M*norm2(v)) + field_energy(c, a)
        cells.append(c)
    return dict(case=case, a=a, target=target, constants=constants, step=0,
                cells=cells, stars=[], history=[], side=side,
                dark=dict(m=5*M, x=[side*t for t in (1.1, -0.3, 0.45)]))


def propose(state, owners, reverse):
    cells = state["cells"]
    blocks = [cells[j::owners] for j in range(owners)]
    if reverse:
        blocks = [list(reversed(cells)) for cells in reversed(blocks)]
    rows = []
    # Threads wait for independent serial children. No nested numerical pool.
    with concurrent.futures.ThreadPoolExecutor(owners) as pool:
        jobs = [pool.submit(worker, state["a"], state["target"], state["step"], block)
                for block in blocks]
        for job in concurrent.futures.as_completed(jobs):
            constants, batch = job.result()
            require(constants == state["constants"], "owner physics mismatch")
            rows.extend(batch)
    return sorted(rows, key=lambda row: row["id"])


def commit(state, rows):
    """Build fresh containers. No change to a parent until every proposal passes."""
    step = state["step"]
    require(len(rows) == len(state["cells"]), "incomplete batch")
    cells, stars = [], list(state["stars"])
    for c, row in zip(state["cells"], rows):
        require((row["id"], row["step"]) == (c["id"], step), "identity")
        m, dm = row["m"], row["dm"]
        require(m > row["cold"] >= 0 and row["heat"] > 0 and
                0 <= row["metals"] <= 0.02*m and dm >= 0 and
                abs(m + dm - c["m"]) < 1e-12*M, "invalid parent")
        cells.append(dict(c, **{k: row[k] for k in ("m", "cold", "heat", "metals", "p", "energy")}))
        if dm:
            stars.append(dict(id=N + step*N + c["id"], parent=c["id"], m=dm,
                              metals=row["dz"], removed_heat=row["du"], v=row["v"], x=c["x"],
                              interval=[step*DT, (step+1)*DT], midpoint=(step+0.5)*DT,
                              activated=(step+1)*DT))
    return dict(state, cells=cells, stars=stars, history=state["history"]+[rows], step=step+1)


def advance(state, owners, end, reverse=False):
    while state["step"] < end:
        rows = propose(state, owners, reverse)
        if state["step"] == 2 and not reverse:
            before = digest(state)
            try:
                commit(state, rows[:-1] + [dict(rows[-1], m=-M)])
            except ValueError as exc:
                require(str(exc) == "invalid parent" and digest(state) == before, "rollback")
            else:
                raise ValueError("invalid transfer accepted")
            rows = propose(state, owners, reverse)
        state = commit(state, rows)
    return state


def run(case, owners):
    require(owners in (1, 4), "owner count")
    start = initial(case)
    middle = advance(start, owners, 2)
    path = Path("midpoint.json")
    path.write_bytes(checkpoint(middle))
    end = advance(middle, owners, 4)
    # Restart in a new interpreter. The one-owner case reverses its traversal.
    restart = subprocess.check_output(
        [sys.executable, "-B", __file__, "restart", str(max(1, owners//2)), str(path)],
        text=True,
    ).strip()
    print(encode(dict(owners=owners, start=start, middle=digest(middle),
                      end=end, restart=restart)).decode(), end="\n\n\n\n")


if __name__ == "__main__":
    if sys.argv[1] == "restart":
        resumed = restore(Path(sys.argv[3]).read_bytes())
        print(digest(advance(resumed, int(sys.argv[2]), 4, reverse=True)))
    else:
        run(sys.argv[1], int(sys.argv[2]))
