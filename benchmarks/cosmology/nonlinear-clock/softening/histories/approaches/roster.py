"""Reproduce the two masks and select the preregistered disjoint encounters."""
import gzip
import json
from math import sqrt

from recipes import HERE, OLD, MID, plans
from crossing import inventory, separation2, EPS, validate
from audit import check, traces
from case import NATIVE, SMALL
from stage import digest, encode, ids
from packet import require

MODES = ("inward", "outward")
REFERENCES = ("finer", "finest")


def load(name):
    return json.loads((HERE/name).read_bytes())


def preflight():
    meta = load("controls.json")
    require(meta["source"] == "0f99f16c8875e2cc8599466eae090b6237e415c7", "overlay revision")
    methods = set()
    for jobs in meta["controls"].values():
        require(len({job["inputs"]["solver"] for job in jobs.values()}) == 1, "harness")
        for job in jobs.values():
            method = job["args"][4]
            check(job, ["timeout", "240", "./solver", "--exact", method, "--nocapture"],
                  {"solver": job["inputs"]["solver"]}, 1, "2Gi")
            require("test " + method + " ... ok" in job["progress"]
                    and "test result: ok. 1 passed; 0 failed" in job["progress"], method)
            methods.add(method)
    expected = {"block::midpoint::tests::" + case for case in (
        "opposite_crossings_include_the_periodic_seam", "tied_and_shared_fast_members_are_held_once",
        "a_crossing_alone_never_blocks_a_faster_proposal", "a_held_pair_still_kicks_reciprocally")}
    expected.add("block_trace::tests::sparse_box_keeps_the_native_files_and_orders_samples")
    expected.add("block::endpoint_tests::slower_particle_records_the_faster_pair_clock_across_the_seam")
    require(methods == expected, "incomplete controls")
    return meta["binary"]


def verify(binary, job, key, plan):
    require(job["plan"] == plan, "case plan " + key)
    inputs = {"solver": binary, "plan.json": digest(encode(plan)), "packed.bin": plan["packed"],
              "adaptive_run.py": digest((HERE.parents[2]/"adaptive_run.py").read_bytes()),
              "crossing.py": digest((HERE/"crossing.py").read_bytes())}
    inputs.update({f: digest((OLD/f).read_bytes()) for f in ("packet.py", "case.py")})
    check(job, ["timeout", "960", "python3", "-B", "crossing.py"], inputs, 8, "20Gi")
    report = json.loads(job["progress"])
    packet = (HERE/"traces"/(key+".json.gz")).read_bytes()
    require(report["key"] == key and report["binary"] == binary
            and report["trace"] == digest(packet) and 0 <= report["momentum_error"] < 1.e-10
            and set(report["files"]) == set(NATIVE) and len(report["end_packet"]) == 64
            and plan["originals"].items() <= report["files"].items()
            and ("middle" not in plan or report["midpoint"] == plan["middle"]), "receipt " + key)
    data = json.loads(gzip.decompress(packet))
    require(set(data) == set(SMALL) | {"bins", "crossings", "points"}
            and all(digest(data[f].encode()) == report["files"][f] for f in NATIVE[:3])
            and all(digest(data[f].encode()) == h for f, h in plan["sparse"].items()),
            "native trace " + key)
    states, pairs = validate(plan, data)
    require(report["candidates"] == len(pairs)
            and all(abs(separation2(data["points"][str(i+1)], data["points"][str(j+1)]) - d[1])
                    < 1.e-16 for (i,j), d in pairs.items()), "midpoint inventory")
    return data, states, pairs, report


def select(cases, repeated=()):
    excluded = set(ids()) | {246758}
    seen = set(excluded)
    result = dict(excluded=sorted(excluded), epochs={}, jobs=[])
    for phase in ("s2", "s1"):
        data, _, pairs, _ = cases[phase+"-refresh"]
        pts = {int(i): x for i, x in data["points"].items()}
        old, new, inward, outward, _ = inventory(data)
        rows = []
        retained = []
        for (u,v), (a,b) in sorted(pairs.items(), key=lambda e: (min(e[1]), e[0])):
            i, j = u+1, v+1
            if i in excluded or j in excluded:
                reason = "prior"
            elif i in seen or j in seen:
                reason = "used"
            elif any(separation2(pts[x], pts[y]) < 4.6875**2 for x in (i,j) for y in retained):
                reason = "nearby"
            else:
                reason = "selected"
                seen.update((i,j))
                retained.extend((i,j))
            rows.append(dict(first=i, second=j, direction="inward" if b < EPS**2 else "outward",
                             start=sqrt(a), middle=sqrt(b), choice=reason,
                             opening=max(old[u],old[v]), proposed=max(new[u],new[v])))
        totals = {k: sum(a != b for a,b in zip(new,mask))
                  for k,mask in zip(MODES,(inward,outward))}
        result["epochs"][phase] = dict(delayed=totals, pairs=rows)
        result["jobs"].extend(phase+"-"+k for k in MODES if totals[k])
        if phase == "s1" and pairs:
            result["jobs"].extend(phase+"-"+k for k in REFERENCES)
    result["jobs"].extend("s2-"+k for k in REFERENCES if k in repeated)
    return result


def baselines():
    binary = preflight()
    saved = traces()
    jobs = load("baselines.json")
    require(set(jobs) == {"s1-refresh", "s2-refresh"}, "baseline inventory")
    specs = dict(plans())
    cases = {k: verify(binary, j, k, specs[k]) for k,j in jobs.items()}
    for key, (_, states, _, _) in cases.items():
        require(states == saved[key[:2]+"-fine"], "registered baseline")
    return cases


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--missing", nargs="*", default=(), choices=REFERENCES)
    print(json.dumps(select(baselines(), parser.parse_args().missing), indent=2, sort_keys=True))
