"""Audit the gravity driver with local Lloyd geometry on the recorded layouts."""
from hashlib import sha256
from math import isfinite
import sys
import unittest

from test_held_trajectory import open_pinned
from test_held_archive import BASE, baseline, check_kicks, inspect_state, ledger, require

ROOT = BASE / "6f7f9daa9b"
DATA = ROOT / "geometry.zip"
PIN = "62ba62559324fa49e017e83585c4f99747f3881e0baa05720f2540b775e0e362"
PROFILE = "27cc36054ea891ca013d9969febc9c27c30a5cf9dea1a55a89e9c1d3a2df5540"
CANDIDATE = "28b62754b96b3644229f5620cd1910f08dd9562db7d31dd948f5e462fef3aa26"
PHASES = ("opening motion restage proof geometry tessellate prediction plan projection "
          "rates flux induction correction sweep").split()


def read_run(data, job, r, local, profile):
    out = data[f"{job}/out-{r}.log"].decode().splitlines()
    err = data[f"{job}/rank-{r}.log"].decode().splitlines()
    tag, elapsed, kib = err.pop().split()
    require(tag == "COST" and 0 < float(elapsed) and isfinite(float(elapsed)) and int(kib) > 0, "time or RSS")
    phases = {}
    counts = {}
    kicks = []
    for line in err:
        tag, *items = line.split()
        if tag == "KICK":
            kicks.append(line)
            continue
        require(profile and tag in ("CYCLE", "PHASE"), "unexpected instrumentation")
        if tag == "PHASE":
            require(len(items) == len(PHASES), "gas phase count")
            names = PHASES
        else:
            require(len(items) == 2, "interval timer")
            names = [items.pop(0)]
        for label, ns in zip(names, items):
            require(int(ns) >= 0, "duration")
            phases[label] = phases.get(label, 0.) + int(ns)/1e9
            counts[label] = counts.get(label, 0) + 1
    if profile:
        require(counts["field"] == 5 and counts["advance"] == 4, "gravity intervals")
        if local:
            require(all(counts.get(k) == 16 for k in PHASES), "gas updates")
            require(0 < phases["tessellate"] <= phases["geometry"] <= phases["tick"],
                    "nested geometry timers")
    return out, kicks, float(elapsed), int(kib), phases


def trajectory(data, ref, job, mode, clock, ranks, begin, end, profile=False, executable=CANDIDATE):
    gas, trace = ref[clock]
    exe = PROFILE if profile else executable
    stats = inspect_state(data[f"{job}/end.bin"], 8, True, clock == "fine", gas[:end], exe,
                          band=(3, True))
    owners = []
    ranks_seen = []
    solve = gather = 0
    for r in range(ranks):
        out, forces, elapsed, kib, phases = read_run(data, job, r, mode != "serial", profile)
        physical = [row for row in out if not row.startswith("OWNER ")]
        require(physical == (trace[2*begin:2*end] if r == 0 else []), "trajectory")
        for record in out:
            if record.startswith("OWNER "):
                require(int(record.split()[1]) == r, "reporter")
                owners.append(record)
        if mode in ("local", "slabs"):
            _, received, assembly = check_kicks(forces, r, ranks, gas, clock == "fine", begin, end)
            solve += received
            gather += assembly
        else:
            require(not forces, "unexpected slabs")
        ranks_seen.append((elapsed, kib, phases))
    if mode == "serial":
        require(not owners, "serial owner rows")
        audit = {"windows": []}
    else:
        audit = ledger(owners, ranks, {i: gas[i//4]["cells"] for i in range(4*begin, 4*end)})
        require(min(audit["commits"]) > 0, "inactive owner")
    slowest = max(ranks_seen, key=lambda a: a[0])
    return dict(seconds=slowest[0], rss=max(row[1] for row in ranks_seen), costs=slowest[2],
                state=stats, windows=audit["windows"], solve=solve, gather=gather)


def review(data):
    ref = baseline()
    profile = data["profile/cases.jobs"].decode().splitlines()
    one = data["new/cases.jobs"].decode().splitlines()
    four = data["new/four.jobs"].decode().splitlines()
    require(profile == [
        "7235 serial mixed 1 1 7191",
        "7236 serial fine 1 1 7193",
        "7237 owners mixed 2 2 7192",
        "7238 slabs mixed 2 2 7192",
        "7239 slabs mixed 4 2 7192",
        "7240 slabs fine 2 2 7194"
    ], "timing sample")
    require(one + four == [
        "7283 serial mixed one 1 1",
        "7284 serial fine one 1 1",
        "7285 local mixed one 2 2",
        "7286 slabs mixed one 2 2",
        "7287 local mixed one 4 2",
        "7288 slabs mixed one 4 2",
        "7289 local fine one 2 2",
        "7292 serial mixed four 1 1",
        "7293 slabs mixed four 4 2",
        "7294 local mixed four 4 2",
        "7295 local mixed four 4 2 7285"
    ] and len(one) == 7, "solver sample")
    for tag, exe in (("profile", PROFILE), ("new", CANDIDATE)):
        require(data[f"{tag}/binary.sha256"].decode().split() == [exe, "adaptive-mpi"], "build")
    controls = {}
    measurements = {}
    for trial, rows in ((True, profile), (False, one + four)):
        for row in rows:
            job, mode, clock, *opts = row.split()
            if trial:
                p, nodes, _ = opts
                begin, end = 0, 1
            else:
                limit, p, nodes, *origin = opts
                begin = int(bool(origin))
                end = 1 if limit == "one" else 4
                prefix = dict(serial="", slabs="slabs-", local="local-slabs-")[mode]
                source = f"run-{origin[0]}/end.bin" if origin else "new"
                plan = f"{mode} {p} owner-density-{prefix}live8-pair3-{clock}-{limit} {source}"
                require(data[f"{job}/layout"].decode().strip() == plan, "invocation")
            require(int(nodes) == min(int(p), 2), "allocation")
            native = data[f"{job}/end.bin"]
            key = trial, clock, end
            if mode == "serial":
                controls[key] = native
            require(native == controls[key], "checkpoint differs from serial")
            measurements[int(job)] = trajectory(
                data, ref, job, mode, clock, int(p), begin, end, profile=trial)
    return measurements


class LocalGravity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = open_pinned(DATA, PIN)
        cls.results = review(cls.data)

    def test_profile(self):
        patch = ROOT / "profile.patch.gz"
        self.assertEqual(sha256(patch.read_bytes()).hexdigest(),
                         "3acb93dd6e9eec7057aaa9f51e33936198ccb3f97c8312d37b13d2f6dae33b24")
        cost = self.results[7239]["costs"]
        self.assertGreater(cost["tessellate"], cost["field"])
        self.assertGreater(cost["opening"], cost["field"])

    def test_local_and_routed_work(self):
        for a, b in ((7285, 7286), (7287, 7288), (7294, 7293)):
            for name in ("windows", "solve", "gather", "state"):
                self.assertEqual(self.results[a][name], self.results[b][name])
        self.assertEqual(self.results[7294]["state"]["cells"], 62)
        self.assertEqual(self.results[7295]["windows"], self.results[7294]["windows"][4:])
        self.assertEqual(sum(r["sent_pending"] for r in self.results[7294]["windows"]), 88)
        self.assertNotEqual(self.data["7283/end.bin"], self.data["7284/end.bin"])

    def test_damaged_restart(self):
        key = "7295/end.bin"
        with self.assertRaisesRegex(ValueError, "checkpoint differs"):
            review({**self.data, key: self.data[key][:-1]})

    def test_lost_owner_or_force(self):
        ref = baseline()
        for name, prefix, reason in (("out", b"OWNER ", "rank coverage"),
                                     ("rank", b"KICK ", "boundary count")):
            key = f"7295/{name}-0.log"
            lines = self.data[key].splitlines(keepends=True)
            del lines[next(i for i, line in enumerate(lines) if line.startswith(prefix))]
            changed = {**self.data, key: b"".join(lines)}
            with self.assertRaisesRegex(ValueError, reason):
                trajectory(changed, ref, 7295, "local", "mixed", 4, 1, 4)


if __name__ == "__main__":
    if sys.argv[1:] == ["--report"]:
        for job, result in review(open_pinned(DATA, PIN)).items():
            print(job, result["seconds"], result["rss"], result["solve"], result["gather"],
                  sum(w["sent_pending"] for w in result["windows"]), result["costs"])
    else:
        unittest.main()
