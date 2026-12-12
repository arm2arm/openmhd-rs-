"""Reconcile the same-worker ABBA comparisons with two builds and four REANA probes."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from reduce import build_info, digest, outputs, read, require


def summary(before, after, timing):
    builds = {key: build_info(root / "compatible") for key, root in (("before", before), ("after", after))}
    result = {}
    for key, probe in timing["cases"].items():
        folder = after / ("speed-" + key)
        out, uid = outputs(folder)
        data = read(out / "comparison.json")
        case = data["case"]
        require(case == read(folder / "stage/case.json") and case["matrix"] == key and case["builds"] == builds
                and case["source"] == timing["build"]["source"] and case["flag"] == timing["flag"],
                "registered before and after programs")
        for label, identity in builds.items():
            raw = gzip.decompress((folder / "stage" / (label + ".gz")).read_bytes())
            require(hashlib.sha256(raw).hexdigest() == identity["binary_sha256"], "native executable")
        reference = gzip.decompress((folder / "stage/reference.gz").read_bytes())
        require(hashlib.sha256(reference).hexdigest() == probe["trace"], "verified timing probe")
        prefix = hashlib.sha256(b"".join(reference.splitlines(keepends=True)[:34])).hexdigest()
        records = data["records"]
        require([r["version"] for r in records] == ["before", "after", "after", "before"]
                and all(r["stdout"] == prefix for r in records), "ordered repeats and identical science")
        means = {}
        for label in builds:
            group = [r for r in records if r["version"] == label]
            require(len({r["checkpoint"] for r in group}) == 1, "identical checkpoint within each build")
            for run in group:
                require([r["step"] for r in run["timings"]] == list(range(1, 17)), "16 accepted steps")
            rows = [r for run in group for r in run["timings"][1:]]
            means[label] = dict(total=sum(r["total_ns"] for r in rows) / len(rows) / 1e9,
                                rates=sum(r["predictor_rates_ns"] + r["accepted_rates_ns"]
                                          for r in rows) / len(rows) / 1e9,
                                repeats=[sum(r["total_ns"] for r in t["timings"][1:]) / 15 / 1e9 for t in group],
                                checkpoint=group[0]["checkpoint"])
        ratio = means["before"]["total"] / means["after"]["total"]
        result[key] = dict(workflow=uid, receipt=digest(out / "comparison.json"), stage_prefix=prefix,
                           seconds_per_step=means, speedup=ratio)
    require(len(result) == len({row["workflow"] for row in result.values()}) == 4, "four paired cases")
    return dict(schema="openmhd-c03-worker-comparison-v1", builds=builds, cases=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("reference", type=Path)
    args = parser.parse_args()
    print(json.dumps(summary(args.before, args.after, read(args.reference)), indent=2, allow_nan=False))
