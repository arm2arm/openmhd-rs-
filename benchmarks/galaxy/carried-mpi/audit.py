"""Replay both stored states and independently sum the native galaxy rows."""
import json
from hashlib import sha256
from math import fsum, hypot
from pathlib import Path
import struct
import sys

from compare import N, WIDTH, need, read, table


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def audit_state(values, ranks, epoch, seed):
    gas = list(struct.iter_unpack("<22d", values[27*8:(27+22*N)*8]))
    dark = list(struct.iter_unpack("<8d", values[(27+22*N)*8:]))
    row = struct.unpack_from("<27d", values)
    need(list(row) == epoch and len(gas) == N and len(dark) == 64, "state record")
    need(all(p[1] > 0 for p in dark) and all(q[21] >= 0 for q in gas), "mass or heat")
    if seed == 0:
        need(not any(row[11:22]), "zero-field accounts")
    else:
        need(row[16] > 0 and fsum(q[21] for q in gas) > 0, "missing magnetic update")

    # Use compensated sums over the exported states, outside the solver.
    kinetic = fsum(0.5 * hypot(*q[8:11])**2 / q[4] for q in gas)
    kinetic += fsum(0.5 * p[1] * hypot(*p[5:8])**2 for p in dark)
    thermal = fsum(q[6] for q in gas)
    owed = fsum(q[13] for q in gas)
    magnetic = fsum(0.5 * q[7] * hypot(*q[15:18])**2 for q in gas)
    momentum = [fsum(q[8+k] for q in gas) + fsum(p[1]*p[5+k] for p in dark)
                for k in range(3)]
    totals = {
        3: fsum(q[4] for q in gas), 4: fsum(p[1] for p in dark),
        5: kinetic, 6: thermal, 8: owed, 9: fsum([kinetic, thermal, row[7], owed, magnetic]),
        16: magnetic, 17: fsum(q[7]*hypot(*q[15:18]) for q in gas),
        18: max(hypot(*q[15:18]) for q in gas),
        22: momentum[0], 23: momentum[1], 24: momentum[2],
    }
    error = max(abs(row[k]-v)/max(1., abs(row[k])) for k,v in totals.items())
    need(error <= 1e-11, "independent sums")
    boundaries = [1024*(4*i//ranks) for i in range(1, ranks)]

    def owner(index):
        return sum(index >= cut for cut in boundaries)

    changed = sum(owner(i) != owner(q[0]-64) for i,q in enumerate(gas))
    need(bool(changed) == (ranks > 1), "ownership did not change")
    return dict(step=int(row[1]), ranks=ranks, changed_from_initial=changed,
                independent_error=error, energy=totals[9], mass=totals[3]+totals[4],
                min_mass=min(q[4] for q in gas), min_internal=min(q[6] for q in gas),
                min_volume=min(q[7] for q in gas), magnetic=magnetic,
                total_heat=fsum(q[21] for q in gas))


def audit():
    receipt = json.loads(Path("comparison.json").read_bytes())
    read("compare.py", receipt["code"])
    manifest = json.loads(read("cases.json", receipt["manifest"]))
    verified = table(manifest)
    verified.update(code=receipt["code"], manifest=receipt["manifest"])
    need(verified == receipt and receipt["passed"], "comparison changed")
    states = {}
    for case, record in sorted(manifest["cases"].items()):
        result = json.loads(read(case+".json", record["result"]))
        plan = result["plan"]
        need(plan["inputs"]["run.py"] == digest("run.py"), "runner mismatch")
        need(record["workflow"]["name"] == "om26-m561-"+record["plan"][:10]+"-"+case,
             "workflow identity")
        calls = result["calls"]
        if case.startswith("invalid-"):
            need(result["rejected"] == plan["action"] and calls[-1]["ranks"] == 3,
                 "missing guard")
            continue
        data = read(case+".bin", result["physical"])
        size = 8*WIDTH
        need(len(data) == 2*size and len(result["rows"]) == 2, "history length")
        states[case] = [audit_state(data[size*i:size*(i+1)], calls[i if len(calls)>1 else 0]["ranks"],
                                    result["rows"][i], plan["seed"]) for i in range(2)]
        for call in calls:
            ranks = call["ranks"]
            expected = 1 if len(calls) == 2 else 2
            for profile in call["profiles"]:
                phases = profile["phases"]
                need(profile["peak_bytes"] > 0, "RSS")
                steps, nanos, _, _, tx, rx, _ = phases["magnetic step"]
                need(steps == expected and nanos > 0 and (ranks == 1 or min(tx,rx) > 0),
                     "step profile")
                if call["leg"] == "reference":
                    continue
                rank = profile["rank"]
                own = 1024*(4*(rank+1)//ranks - 4*rank//ranks)
                layouts = profile["layouts"]
                need(layouts and all(n == N and m == own and m <= f <= n and m <= g <= n
                                     for n,m,f,g in layouts), "layout")
                for name in ("field input", "field output", "gas divide", "field divide",
                             "field rollback copy", "divided galaxy flow", "gas unite", "field unite"):
                    need(phases[name][0] == steps, "incomplete "+name)
            for name in ("magnetic step", "gravity", "divided galaxy flow", "gas unite", "field unite"):
                if name in call["profiles"][0]["phases"]:
                    need(sum(p["phases"][name][4]-p["phases"][name][5]
                             for p in call["profiles"]) == 0, "traffic "+name)
    return dict(binary=manifest["binary"], source=manifest["revision"],
                comparison=digest("comparison.json"), states=states,
                profiles=receipt["profiles"])


if __name__ == "__main__":
    raw = (json.dumps(audit(), sort_keys=True, indent=2)+"\n").encode()
    if sys.argv[1:] == ["--record"]:
        Path("profiles.json").write_bytes(raw)
    need(raw == Path("profiles.json").read_bytes(), "profile table changed")
    print("RESULT", sha256(raw).hexdigest())
