"""Recheck the recorded REANA outputs and compare the registered hot gas controls."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from case import audit, digest, need

MODES = ("direct", "passive", "carbon")
SIDES = (8, 16)
STEPS = (4, 8)


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def name(mode, side, steps, ranks=1):
    return f"{mode}-{side}-{steps}-{ranks}"


def compare(new, old):
    channels = {
        "loss": ("CHANNELS", 1), "bondi": ("SAMPLE", 4), "radius": ("SAMPLE", 1),
        "density": ("SAMPLE", 2), "sound": ("SAMPLE", 3), "growth": ("TRANSFER", 1),
        "temperature_min": ("LIMITS", 2), "temperature_max": ("LIMITS", 3),
    }
    return {k: new[row][i]/old[row][i]-1 for k, (row, i) in channels.items()}


def reduce(cases, records):
    serial = list(product(MODES, SIDES, STEPS))
    pairs = [("carbon", 16, 4)]+[(m, 16, 8) for m in MODES]
    jobs = [(*k, 1) for k in serial]+[(*k, 3) for k in pairs]
    names = {name(*k) for k in jobs}
    receipts = records["cases"]
    need(names == set(cases) == set(receipts), "case coverage")
    need(len({r["workflow"]["name"] for r in receipts.values()}) == len(names), "jobs")
    build = records["build"]
    need(all(c["status"] == c["warnings"] == 0 for c in build["commands"]), "build")
    inputs = cases["direct-8-4-1"]["plan"]["inputs"]
    need(inputs["case.py"] == digest(Path("case.py")) and
         inputs["solver.gz"] == build["solver"]["gz"] and
         inputs["build.json"] == build["report"], "inputs")
    values = {}
    identities = {}
    for mode, side, steps, ranks in jobs:
        key = name(mode, side, steps, ranks)
        run, receipt = cases[key], receipts[key]
        plan = dict(mode=mode, side=side, steps=steps, ranks=ranks,
                    source=build["source"], inputs=inputs)
        need(receipt["workflow"]["status"] == "finished" and
             sha256(encode(run)).hexdigest() == receipt["report"] and
             sha256(encode(plan)).hexdigest() == receipt["plan"] and
             plan == run["plan"] and run["binary"] == build["solver"]["raw"] and
             run["log"] == receipt["log"], key)
        data = values[key] = run["values"]
        checked = audit(data)
        need(checked == run["audit"], key+" audit")
        identity = bytes(data["IDENTITY"]).hex()
        need(identity == identities.setdefault(mode, identity), key+" table")
        ref = cases[name("direct", side, 4)]["values"]
        need(data["FIRST"] == ref["FIRST"] and data["UNITS"] == ref["UNITS"], key+" IC")
    need(len(set(identities.values())) == 3 and identities["direct"] == "00"*32, "model")
    previous = json.loads(Path("reference.json").read_bytes())
    need(digest(Path("reference.json")) == records["reference"] and
         previous["plan"]["ranks"] == 3 and previous["audit"]["passed"] and
         previous["values"] == values["carbon-16-4-3"] == values["carbon-16-4-1"],
         "original three-rank comparison")
    mpi = {name(*k): values[name(*k, 3)] == values[name(*k)] for k in pairs}
    time = {f"{m}-{n}": compare(values[name(m, n, 8)], values[name(m, n, 4)])
            for m, n in product(MODES, SIDES)}
    spatial = {f"{m}-{s}": compare(values[name(m, 16, s)], values[name(m, 8, s)])
               for m, s in product(MODES, STEPS)}

    def model(new, old):
        return {f"{n}-{s}": compare(values[name(new, n, s)], values[name(old, n, s)])
                for n, s in product(SIDES, STEPS)}

    primordial = model("passive", "direct")
    failures = [k+" MPI" for k, ok in mpi.items() if not ok]
    failures.extend(k+" budget" for k, r in cases.items() if not r["audit"]["passed"])
    for label, rows in [("time", time), ("primordial", primordial)]:
        for key, row in rows.items():
            failures.extend(f"{label} {key} {q}" for q in ("loss", "bondi")
                            if abs(row[q]) > .01)
    worst = {group: max(abs(v) for run in cases.values() for v in run["audit"][group].values())
             for group in ("balances", "relative")}
    return dict(passed=not failures, failures=failures, worst=worst, tables=identities,
                mpi=mpi, eight_over_four=time, fine_over_coarse=spatial,
                passive_over_direct=primordial, carbon_over_passive=model("carbon", "passive"))


if __name__ == "__main__":
    files = [Path(p) for p in ("cases.json", "receipts.json", "reference.json", "case.py", "reduce.py")]
    result = reduce(*(json.loads(p.read_bytes()) for p in files[:2]))
    result["inputs"] = {p.name: digest(p) for p in files}
    out = Path("result.json")
    out.write_bytes(encode(result))
    print("Verified", digest(out))
