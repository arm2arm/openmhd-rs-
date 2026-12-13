"""Check the tracked face histories and reproduce the per-run reductions."""
import gzip
import json
from hashlib import sha256
from pathlib import Path
from uuid import UUID

from review import compare, require

ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m4_topology_clocks"


def verify(folder):
    report = json.loads((folder / "checks.json").read_bytes())
    source = report["source"]
    require(len(bytes.fromhex(source)) == 20 and source[:10] == folder.name, "wrong source")
    data = (folder / "traces.json.gz").read_bytes()
    require(sha256(data).hexdigest() == report["traces_sha256"], "packet digest")
    traces = json.loads(gzip.decompress(data))
    expected, workflows, reduced = set(), set(), {}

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
    for platform, cases in [("reana", report["cases"]),
                            ("newton", report.get("newton", {}).get("cases", {}))]:
        if not cases:
            continue
        successful = []
        for name, row in sorted(cases.items()):
            key = platform + "/" + name
            expected.add(key)
            log = traces[key].encode()
            failed = "error" in row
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
        print(folder.name, platform, len(successful), "completed of", len(cases))
    require(expected == set(traces), "unidentified or missing records")
    require(reduced == report.get("metrics", {}), "reduction mismatch")
    return reduced


if __name__ == "__main__":
    packets = sorted(ROOT.glob("*/checks.json"))
    require(packets, "no packets found")
    for path in packets:
        verify(path.parent)
