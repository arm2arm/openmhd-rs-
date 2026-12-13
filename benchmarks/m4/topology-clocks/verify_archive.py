"""Check the tracked face histories and reproduce the per-run reductions."""
import gzip
import json
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from review import compare, read_trace, require

ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m4_topology_clocks"
CONTROLS = ("smooth", "birth", "death", "cross", "shear", "offset")
PROFILES = {
    # Paths, expected rejections and the number of registered uniform cases.
    "ff7e80ed0c": ((), CONTROLS[1:5], 5),
    "c62a5b699c": ((), CONTROLS[1:], 6),
    "c5ed453313": ((), (), 6),
    "4b3ecb5ffe": (("offset", "shear", "fluid", "lloyd"), ("lloyd",), 6),
    "af017dc984": (("jitter",), (), 6),
    "8d042f6fc7": (("chain",), ("chain",), 6),
    "65d8ef1109": (("lloyd", "jitter"), (), 6),
    "e8193869e1": (("offset", "shear", "fluid", "lloyd", "jitter", "chain"), (), 6),
}


def check_platforms(traces, reduced):
    a, b = reduced["reana"], reduced["newton"]
    require(a.keys() == b.keys(), "platform coverage")
    largest = 0.
    for name in a:
        for u, v in zip(a[name]["branches"], b[name]["branches"]):
            require(all(u.get(k) == v.get(k) for k in
                        ("steps", "births", "deaths", "commits", "mixed", "contacts")),
                    "different clocks or contacts on " + name)
        x, y = [read_trace(traces[host + "/" + name].encode())[1]
                for host in ("reana", "newton")]
        require(len(x[0]) == len(y[0]), "mismatched state layout")
        largest = max(largest, max(abs(i - j) for l, r in zip(x, y) for i, j in zip(l, r)))
    print("Maximum endpoint difference across machines", format(largest, ".6g"))


def verify(folder):
    report = json.loads((folder / "checks.json").read_bytes())
    source = report["source"]
    require(len(bytes.fromhex(source)) == 20 and source[:10] == folder.name, "wrong source")
    data = (folder / "traces.json.gz").read_bytes()
    require(sha256(data).hexdigest() == report["traces_sha256"], "packet digest")
    traces = json.loads(gzip.decompress(data))
    expected, workflows, reduced = set(), set(), {}
    paths, rejected, count = PROFILES[folder.name]
    required = {p + "-uniform-rest" for p in CONTROLS[:count]}
    required.update(p + "-wave-" + frame for p in paths for frame in ("rest", "sync", "boost"))
    require(("newton" in report) == (folder.name not in {"c62a5b699c", "8d042f6fc7"}),
            "Newton coverage")

    def workflow(row, status="finished"):
        uid = UUID(row["workflow"])
        require(uid not in workflows and row["status"] == status, "workflow status or reuse")
        workflows.add(uid)

    for build in report["reana"].values():
        workflow(build)
        require(build["commands"] and all(c["status"] == 0 for c in build["commands"]),
                "build failure")
        require(build.get("tests", {}).get("failed", 0) == 0, "test failure")
    for item in report.get("geometry", {}).values():
        workflow(item)
    if folder.name in {"65d8ef1109", "e8193869e1"}:
        for key, counts in [("event-build", (5, 0)), ("suite-opt1", (877, 10))]:
            row = report["reana"][key]["tests"]
            require((row["passed"], row["ignored"]) == counts, "test inventory " + key)
        jobs = list(report["newton"]["cargo"].values())
        require(len(jobs) == 1 and jobs[0]["tests"] == dict(passed=5, ignored=0, failed=0)
                and "receipt" in jobs[0], "Newton preflight")
    if folder.name == "65d8ef1109":
        require(len(report["geometry"]) == 10, "missing geometry regressions")
        for key, counts in [("mpi-tests", (25, 0)), ("restart-debug", (1, 0))]:
            row = report["reana"][key]["tests"]
            require((row["passed"], row["ignored"]) == counts, "test inventory " + key)
        require(report["reana"]["mpi"]["binary"], "MPI binary")
    for platform, cases in [("reana", report["cases"]),
                            ("newton", report.get("newton", {}).get("cases", {}))]:
        if platform == "newton" and "newton" not in report:
            continue
        require(set(cases) == required, "case inventory")
        successful = []
        for name, row in sorted(cases.items()):
            key = platform + "/" + name
            expected.add(key)
            log = traces[key].encode()
            failed = "error" in row
            require(failed == (name.split("-")[0] in rejected), "unexpected outcome " + key)
            if platform == "reana":
                workflow(row, "failed" if failed else "finished")
                require((row["exit"] != 0) == failed, "exit status")
            digest = row["sha256" if platform == "reana" else "log"]
            require(sha256(log).hexdigest() == digest, key)
            if failed:
                require(log.decode().splitlines()[-1][:190] == row["error"] and b"PASS " not in log,
                        "unconfirmed rejection")
            else:
                require(log.decode().splitlines()[-1] == "PASS " + name.replace("-", " "),
                        "wrong case")
                successful.append(log)
        if successful:
            reduced[platform] = compare(successful)
            for name, result in reduced[platform].items():
                require(result.get("sync_passed", True) and result.get("boost_passed", True),
                        "paired comparison failed " + name)
        print(folder.name, platform, len(successful), "completed of", len(cases))
    require(expected == set(traces), "unidentified or missing records")
    require(reduced == report.get("metrics", {}), "reduction mismatch")
    if "newton" in reduced:
        check_platforms(traces, reduced)
    return reduced


if __name__ == "__main__":
    packets = sorted(ROOT.glob("*/checks.json"))
    require({p.parent.name for p in packets} == PROFILES.keys(), "archive inventory")
    for path in packets:
        verify(path.parent)
