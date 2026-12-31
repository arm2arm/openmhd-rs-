"""Reconcile each REANA job and applied bin against the frozen C1 inputs."""
import gzip
import json
from math import hypot

from plans import HERE, OLD, plans
from trial import BASE, DIVISORS, TARGET, validate
from audit import check, traces
from case import NATIVE, SMALL
from packet import digest, require
from stage import encode, ids


def load(name):
    return json.loads((HERE/name).read_bytes())


def preflight():
    meta = load("controls.json")
    require(meta["source"] == "c107effc0d2429d723ddce4b3b91c6541d56f4ba", "overlay revision")
    methods = set()
    for jobs in meta["controls"].values():
        require(len({job["inputs"]["solver"] for job in jobs.values()}) == 1, "harness")
        for job in jobs.values():
            method = job["args"][4]
            check(job, ["timeout", "240", "./solver", "--exact", method, "--nocapture"],
                  {"solver": job["inputs"]["solver"]}, 1, "2Gi")
            require("test " + method + " ... ok" in job["progress"]
                    and "test result: ok. 1 passed; 0 failed" in job["progress"],
                    "method " + method)
            methods.add(method)
    expected = {"block::midpoint::tests::" + case for case in (
        "ranking_uses_pair_clock_periodicity_and_id", "only_and_except_are_complementary",
        "replay_keeps_unmodified_states_and_steps", "a_single_faster_clock_keeps_reciprocal_kicks")}
    expected.add("block_trace::tests::sparse_box_keeps_the_native_files_and_orders_samples")
    expected.add("block::endpoint_tests::slower_particle_records_the_faster_pair_clock_across_the_seam")
    require(methods == expected, "missing preflight")
    return meta["binary"]


def verify(binary, job, key, plan):
    require(job["plan"] == plan, "case plan " + key)
    inputs = {"solver": binary, "plan.json": digest(encode(plan)), "packed.bin": plan["packed"],
              "adaptive_run.py": digest((HERE.parents[2]/"adaptive_run.py").read_bytes()),
              "trial.py": digest((HERE/"trial.py").read_bytes())}
    inputs.update({f: digest((OLD/f).read_bytes()) for f in ("packet.py", "case.py")})
    check(job, ["timeout", "960", "python3", "-B", "trial.py"], inputs, 8, "20Gi")
    report = json.loads(job["progress"])
    packet = (HERE/"traces"/(key+".json.gz")).read_bytes()
    require(report["key"] == key and report["binary"] == binary
            and report["trace"] == digest(packet) and 0 <= report["momentum_error"] < 1.e-10
            and set(report["files"]) == set(NATIVE)
            and plan["originals"].items() <= report["files"].items(), "receipt " + key)
    data = json.loads(gzip.decompress(packet))
    require(set(data) == set(SMALL) | {"bins", "neighbours"}
            and all(digest(data[f].encode()) == report["files"][f] for f in NATIVE[:3])
            and all(digest(data[f].encode()) == h for f, h in plan["sparse"].items()),
            "native trace " + key)
    states, neighbours, bins = validate(plan, data)
    require(report["candidates"] == len(neighbours)
            and report["focus"] == (int(neighbours[0]["id"]) if neighbours else None),
            "candidate inventory " + key)
    return states, neighbours, bins, report


def collect(baselines_only=False):
    binary = preflight()
    saved = traces()
    jobs = load("baselines.json")
    require(set(jobs) == {"refresh", "joint"}, "baselines")
    expected = set(jobs)
    if not baselines_only:
        others = load("interventions.json")
        expected = set(DIVISORS)
        if json.loads(jobs["refresh"]["progress"])["focus"] is None:
            expected -= {"only", "except"}
        require(set(others) == expected - jobs.keys(), "interventions")
        jobs.update(others)
    require(len({r["name"] for r in jobs.values()}) == len(jobs), "workflow identity")
    results = {k: verify(binary, jobs[k], k, plan) for k, plan in plans() if k in expected}
    data = {"coarse": saved["a2-coarse"]}
    summary = {}
    refresh, base_pairs, base_bins, base_report = results["refresh"]
    for k, (states, neighbours, bins, report) in results.items():
        data[k] = states
        if k in ("refresh", "joint"):
            require(states == saved["s2-fine" if k == "refresh" else "s2-joint"],
                    "original trajectory " + k)
        for i in ids():
            start = states[i][0]
            coarse = data["coarse"][i][0]
            require(all(start[f] == coarse[f] for f in ("x0", "q0", "g0", "pm0", "start"))
                    and states[i][-1]["end"] == coarse["end"], "matched input or epoch")
        if k in BASE:
            require(report["midpoint"] == base_report["midpoint"] and bins[:2] == base_bins[:2]
                    and all(states[i][0] == refresh[i][0] for i in ids())
                    and [dict(r, used="") for r in neighbours] == [dict(r, used="") for r in base_pairs],
                    "matched first half " + k)
        old, new, used = bins
        summary[k] = dict(proposed=sum(a != b for a, b in zip(old, new)),
                          changed=sum(a != b for a, b in zip(old, used)),
                          faster=sum(b > a for a, b in zip(old, used)),
                          slower=sum(b < a for a, b in zip(old, used)),
                          first_bin=old[TARGET-1], second_bin=used[TARGET-1],
                          momentum_error=report["momentum_error"])
    return data, base_pairs, summary


def ranking(rows):
    for r in rows:
        distance, force = [hypot(*(float(r[t+k]) for k in "xyz")) for t in ("d", "g")]
        yield {"id": int(r["id"]), "old": int(r["old"]), "new": int(r["new"]),
               "distance": distance, "force": force}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baselines-only", action="store_true")
    _, rows, report = collect(parser.parse_args().baselines_only)
    print(json.dumps(report, indent=2))
    print("changed pair clocks", len(rows))
    print("highest", next(ranking(rows), None))
