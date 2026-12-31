"""Verify the particle clocks, their REANA receipts and the legacy controls."""

from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "active-k08-clocks"))
from replay import BASE, audit, compare, digest, load, require

CASES = set("shared1 shared4 mixed1 mixed4 limit1 limit4 joint1 joint4 retry4".split())


def controls():
    counts = Counter()
    seen = set()
    direct = None
    for name, run in json.loads((HERE / "controls.json").read_bytes()).items():
        out = audit(run, name)
        test = run["args"][-2]
        source = run["source"][:8]
        require(source in name and test not in seen and run["cpu"] == 1 and run["memory"] == "3Gi",
                "duplicate control or resources")
        require(run["args"] == ["timeout", "420", "./solver", "--exact", test, "--nocapture"],
                "test selection")
        require("test " + test + " ... " in out and "test result: ok. 1 passed; 0 failed" in out,
                name + " result")
        seen.add(test)
        counts[source] += 1
        if test.startswith("cosmic::particle_clock::tests::"):
            result = re.search(r"eta=(\S+) bins=(\[.*?\]) dx/L=(\S+) du/scale=(\S+) dp=(\S+)", out)
            eta, bins, dx, du, dp = result.groups()
            errors = list(map(float, (dx, du, dp)))
            direct = dict(eta=float(eta), bins=json.loads(bins), position=errors[0],
                          momentum_per_mass=errors[1], net_impulse=errors[2])
            require(all(0 <= x < 1e-11 for x in errors) and len(set(direct["bins"])) > 1, "oracle")
    require(counts == {"51aaaad7": 26, "556ae86e": 6} and direct is not None, "control set")
    return dict(counts), direct


def read(key, run):
    n = int(key[-1])
    out = audit(run, "j30c4876f9e" + key + "-box")
    require(run["source"].startswith("c4876f9ef") and run["cpu"] == n and run["memory"] == "8Gi",
            "source and resources")
    require(run["args"] == ["timeout", "900", "python3", "-B", "case.py", key], "arguments")
    require(run["inputs"]["case.py"] == digest((HERE / "case.py").read_bytes()), "launcher")
    require(out.splitlines()[-1] == "verified " + key, "missing completion")
    mode = "guard" if key == "retry4" else ("serial" if n == 1 else "divided")
    pattern = rf"COMPLETE mode={mode} rank=(\d+) size={n} pid=(\d+)\n"
    done = re.findall(pattern, out)
    require(sorted(int(i) for i, _ in done) == list(range(n)) and
            len({pid for _, pid in done}) == n, "process set")
    lines = re.sub(pattern, "", out).splitlines()

    def records(tag, steps):
        rows = [json.loads(s[len(tag)+1:]) for s in lines if s.startswith(tag + " ")]
        require([r["step"] for r in rows] == list(steps), key + " " + tag)
        return rows

    shared = key.startswith("shared")
    joint = key.startswith(("joint", "retry", "limit"))
    boxes = records("BOX", range(4))
    holes = records("HOLE", range(1, 4))
    clocks = records("BINS", [] if shared else range(1, 4))
    species = records("SPECIES", range(1, 4) if joint else [])
    offsets = records("OFFSETS", range(1, 4) if joint else [])
    require([b["a"] for b in boxes] == [0.01, 0.0101, 0.010101, 0.010102], key + " epochs")
    for i, b in enumerate(clocks):
        pop, kicks = b["population"], b["kicks"]
        require(len(pop) == len(kicks) and b["intervals"] == 1 << (len(pop)-1), "clock size")
        if not joint:
            require(sum(pop) == 4096, "dark count")
            continue
        row = species[i]
        dm, stars, bh = row["dark"], row["stars"], row["sink"]
        require(sum(dm) == 4096 and sum(stars) == boxes[i]["stars"], "opening species")
        require(bh is None if i == 0 else bh is not None and 0 <= bh < len(pop), "opening sink")
        require(pop == [d+s+int(bh == j) for j, (d, s) in enumerate(zip(dm, stars, strict=True))],
                "species reconstruction")
        if key.startswith("limit"):
            require(len(pop) == 1 and offsets[i]["stars"] == offsets[i]["sink"] == 0., "one bin")
        else:
            require(sum(x > 0 for x in pop) >= 2 and sum(kicks[1:]) > 0, "missing fine kicks")
    return (boxes, holes, clocks), (species, offsets)


def report():
    tests, direct = controls()
    receipts = json.loads((HERE / "runs.json").read_bytes())
    require(set(receipts) == CASES, "MPI workflow set")
    for k in ("solver", "mpi.tar"):
        require(len({v["inputs"][k] for v in receipts.values()}) == 1, "multiple " + k)
    cases, detail = {}, {}
    for key, entry in receipts.items():
        cases[key], detail[key] = read(key, entry)
    for n in ("1", "4"):
        require(cases["shared"+n][:2] == cases["limit"+n][:2], "shared limit")
        for i in range(3):
            require(cases["mixed"+n][i][0] == cases["joint"+n][i][0], "initial agreement")
        require(cases["mixed"+n][0][1] == cases["joint"+n][0][1], "seed interval")
    require(detail["joint1"] == detail["joint4"] == detail["retry4"], "layout and recovery")
    require(detail["limit1"] == detail["limit4"], "one-bin layout")
    old = load("runs.json", BASE)
    reference = dict(cases, mixed1=old["mixed1"], shared1=old["shared1"])
    current = compare(cases, cases, retry="joint")
    prior = compare(cases, reference, retry="joint")
    boxes, holes, bins = cases["joint1"]
    dark, other, _ = cases["mixed1"]
    species, offsets = detail["joint1"]
    require(any(x["stars"] > 0. for x in offsets) and
            boxes[-1]["hash"][2] != dark[-1]["hash"][2], "no change in stellar orbits")
    require(all(math.isfinite(x[k]) and x[k] >= 0. for x in offsets for k in ("stars", "sink")),
            "invalid drift error")
    separation = [math.hypot(*(math.remainder(a-b, 50.) for a, b in
                  zip(x["state"][3:6], y["state"][3:6], strict=True)))
                  for x, y in zip(holes, other, strict=True)]
    return dict(controls=tests, direct=direct, max_relative=current, including_prior=prior,
                bins=bins, opening=species, max_component_drift_vs_outer_mpc_h=offsets,
                sink_separation_from_dark_clock_mpc_h=separation, seed=holes[0]["state"][3:6],
                stellar_counts=[r["stars"] for r in boxes], accreted_msun_per_h=holes[-1]["total"][1]*1e10,
                heat=holes[-1]["total"][2], expected_sfr_msun_yr=[r["budget"][15] for r in boxes[1:]])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
