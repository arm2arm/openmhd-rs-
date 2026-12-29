"""Read-only reduction of ST1 REANA outputs. Never invokes a worker."""

import hashlib
import itertools
import json
import math
import sys
from pathlib import Path

from transfer import CASES, DT, M, N, commit, digest, require

G = 6.67430e-11
LIMITS = dict(mass=1e-12, metals=1e-12, locked=1e-12, momentum=1e-12,
              angular=1e-11, thermal=1e-10, reconstructed=1e-10, jump=1e-10,
              raw=1e-10, adjusted=1e-10)


def potential(objects, eps):
    return -G * math.fsum(
        left["m"] * right["m"] / math.hypot(math.dist(left["x"], right["x"]), eps)
        for left, right in itertools.combinations(objects, 2)
    )


def cross(x, p):
    return [x[j]*p[k] - x[k]*p[j] for j, k in ((1, 2), (2, 0), (0, 1))]


def snapshot(state):
    gas, stars, a = state["cells"], state["stars"], state["a"]
    objects = gas + stars
    p = [[v / a for v in c["p"]] for c in gas] + [
        [s["m"]*v for v in s["v"]] for s in stars]
    spin = [cross(c["x"], q) for c, q in zip(objects, p)]
    w = potential(objects + [state["dark"]], state["side"]/4)
    u = math.fsum(c["heat"] for c in gas)
    magnetic = math.fsum(0.5*c["volume"] * math.hypot(*c["b"])**2/a for c in gas)
    k = math.fsum(0.5*math.hypot(*q)**2/c["m"] for q, c in zip(p, objects))
    return dict(m=math.fsum(c["m"] for c in objects),
                z=math.fsum(c["metals"] for c in objects),
                p=list(map(math.fsum, zip(*p))), l=list(map(math.fsum, zip(*spin))),
                p_scale=math.fsum(math.hypot(*q) for q in p),
                l_scale=math.fsum(math.hypot(*c["x"])*math.hypot(*q)
                                  for c, q in zip(objects, p)),
                W=w, U=u, B=magnetic, K=k, E=u+magnetic+k+w)


def measure(record):
    start, end = record["start"], record["end"]
    case = start["case"]
    require(len(end["history"]) == 4 and len(start["cells"]) == N, "shape")
    require(record["restart"] == digest(end), "restart")
    a = start["a"]
    require(a == (1 if case == "dense" else 0.25), "epoch")
    sn = start["constants"][2]
    base = snapshot(start)
    scale = base["E"] - 2*base["W"]
    peak = dict.fromkeys(LIMITS, 0.)
    totals = dict.fromkeys("formed locked dm dz du evaporated condensed cooled heated".split(), 0.)
    previous, state = base, start
    frames = [base]
    sources = []
    correction = 0.

    def error(name, residual, denominator):
        value = abs(residual) / denominator
        require(math.isfinite(value), name)
        peak[name] = max(peak[name], value)

    for step, rows in enumerate(end["history"]):
        next_state = commit(state, rows)
        if step == 1:
            require(digest(next_state) == record["middle"], "midpoint")
        seen = next_state["stars"][len(state["stars"]):]
        require(len(seen) == sum(r["dm"] > 0 for r in rows), "catalogue")
        for star in seen:
            require(star["activated"] == (step+1)*DT and
                    star["interval"] == [step*DT, (step+1)*DT] and
                    star["midpoint"] == (step+0.5)*DT and
                    star["id"] == N*(step+1)+star["parent"], "activation")
        q_step, split = [], []
        for c, r, current in zip(state["cells"], rows, next_state["cells"]):
            sources.append({k: v for k, v in r.items() if k not in ("p", "v", "energy")})
            require(all(c[k] == current[k] for k in ("b", "volume", "x", "potential")),
                    "geometry or flux")
            for k in totals:
                totals[k] += r[k]
            dm = r["dm"]
            split.append(dm*(c["m"]-dm))
            q = 0.1*sn*r["formed"] + r["heated"] - r["cooled"] - r["du"]
            q_step.append(q)
            error("locked", r["locked"]-0.9*r["formed"], M)
            error("mass", current["m"]+dm-c["m"], M)
            error("metals", current["metals"]+r["dz"]-c["metals"]-0.02*r["locked"], 0.001*M)
            error("metals", (current["metals"]+r["dz"])*dm/c["m"]-r["dz"], 0.001*M)
            error("thermal", current["heat"]-c["heat"]-q, base["U"]/N)
            error("thermal", (current["heat"]+r["du"])*dm/c["m"]-r["du"], base["U"]/N)
            initial_p = math.hypot(*start["cells"][c["id"]]["p"])
            error("momentum", math.dist(c["p"], [a*c["m"]*v for v in r["v"]]), initial_p)
            error("momentum", math.dist(c["p"], [x+a*dm*v for x, v in zip(r["p"],r["v"])]), initial_p)
            magnetic = 0.5*a*c["volume"]*math.hypot(*c["b"])**2
            heat = (r["energy"]-magnetic-0.5*math.hypot(*r["p"])**2/r["m"])/a**2
            error("reconstructed", heat-current["heat"], base["U"]/N)
        jump = -G/(start["side"]/4) * math.fsum(split)
        delta = math.fsum(q_step)
        now = snapshot(next_state)
        require(now["B"] == base["B"] and (now["B"] > 0) == (case != "bare"), "field")
        error("mass", now["m"]-base["m"], base["m"])
        error("metals", now["z"]-base["z"]-0.02*totals["locked"], base["z"])
        error("momentum", math.dist(now["p"], base["p"]), base["p_scale"])
        error("angular", math.dist(now["l"], base["l"]), base["l_scale"])
        error("jump", now["W"]-previous["W"]-jump, abs(base["W"]))
        error("raw", now["E"]-previous["E"]-delta-jump, scale)
        correction += delta+jump
        error("adjusted", now["E"]-base["E"]-correction, scale)
        frames.append(dict(now, predicted_jump=jump, measured_jump=now["W"]-previous["W"],
                           Q=delta, raw_delta=now["E"]-previous["E"],
                           adjusted=now["E"]-base["E"]-correction))
        state, previous = next_state, now
    require(state == end, "state mismatch")
    require(all(totals[k] > 0 for k in ("evaporated", "condensed", "cooled", "formed")), "coverage")
    count = len(end["stars"])
    require(count == 48 if case == "dense" else 0 < count < 48, "draw coverage")
    return dict(births=count, peak=peak, frames=frames, totals=totals, sources=digest(sources),
                middle=record["middle"], final=digest(end),
                failed=[k for k in LIMITS if peak[k] >= LIMITS[k]])


def reduce(directory):
    meta = json.loads((directory / "provenance.json").read_bytes())
    summary = {}
    for case in CASES:
        for owners in (1, 4):
            name = case + str(owners)
            raw = (directory / (name + ".txt")).read_bytes()
            info = meta["runs"][name]
            require(hashlib.sha256(raw).hexdigest() == info["archived_sha256"], "archive")
            require(hashlib.sha256(raw + b"\n"*info["trailing_lfs_removed"]).hexdigest()
                    == info["output_sha256"], "receipt")
            record = json.loads(raw)
            require(record["owners"] == owners and record["start"]["case"] == case, "label")
            result = measure(record)
            if owners == 1:
                summary[case] = result
            else:
                require(summary[case] == result, "owner dependence")
    require(len({summary[c]["sources"] for c in ("early", "bare", "drift")}) == 1,
            "boost or field dependence")
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    require(not any(row["failed"] for row in summary.values()), "limits")


if __name__ == "__main__":
    reduce(Path(sys.argv[1]))
