"""Verify the frozen B-WALL comparison archives without executing a solver."""
from base64 import b64decode, b64encode
from decimal import Decimal
import io
import json
import lzma
from pathlib import Path
import sys
import tarfile

from exports import BINARY, HERE, IMAGE, require, sha

FILES = ("check_exports.py exports.py reduce.py references.jsonl incidents.jsonl policy.json "
         "candidate.fields.json exports.tar.xz exports.json requests.jsonl candidates.jsonl").split()
BAD = {
    "small": ("rest-xp-0", "contact.fast_speed"),
    "nonzero": ("rest-zm-2", "contact.zero_waves"),
    "reversed": ("rest-zm-2", "rest-zm-2.solution.waves: reversed pair"),
    "low-fan": ("gas-xp-0", "state.cfl"),
}
NAMES = ["preflight", "snapshots", "complete", *BAD]
ARCHIVE = HERE / "comparison.json.xz"


def collect(root):
    records = {}
    for case in NAMES:
        d = root / case
        status, = json.loads((d / "status.last").read_bytes())
        name = (d / "intent").read_text().strip()
        require(status["name"] == name and status["status"] == "finished", case)
        step, = json.loads((d / "reana.yaml").read_bytes())["workflow"]["specification"]["steps"]
        packet = sha((d / "packet.txz").read_bytes())
        require(step["commands"][0].startswith("echo '" + packet + "  packet.txz' | sha256sum -c - && "), case)
        key = "kubernetes_"
        require([step[key + k] for k in ("cpu_request", "cpu_limit", "memory_limit")] == ["1", "1", "2Gi"]
                and step["environment"].endswith("@sha256:" + IMAGE), case)
        receipt = (d / "out/receipt").read_text()
        with tarfile.open(d / "packet.txz", "r:xz") as tar:
            for item in FILES + ["execute.sh"] + ([] if case == "preflight" else ["pilot"]):
                require(sha(tar.extractfile(item).read()) + "  " + item in receipt.splitlines(), item)
        records[case] = dict(workflow=name + "." + str(status["run_number"]), packet=packet,
                             started=status["started"], ended=status["ended"], receipt=receipt,
                             script=(d / "execute.sh").read_text(),
                             report=b64encode((d / "out/report.txz").read_bytes()).decode())
    return records


def verify(records):
    require(set(records) == set(NAMES), "workflow inventory")
    for case in NAMES:
        row = records[case]
        require(row["workflow"] == "om-wallcmp-9e1b407a-" + case + ".1", case)
        require(row["started"] <= row["ended"], case)
        lines = row["receipt"].splitlines()
        require(lines[1] == "x86_64" and lines[4] == "2147483648" and lines[-1] == "complete", case)
        require("verified " + case in lines and "status 0" in lines, case)
        require(sha(row["script"].encode()) + "  execute.sh" in lines, case)
        for key in FILES:
            require(sha((HERE / key).read_bytes()) + "  " + key in lines, key)
        if case != "preflight":
            pilot = records["preflight"]
            require(row["started"] >= pilot["ended"] and sha(pilot["receipt"].encode()) + "  pilot" in lines,
                    "preflight dependency")
        blob = b64decode(row["report"], validate=True)
        require(sha(blob) + "  report.txz" in lines, case)
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:xz") as tar:
            require(len(set(tar.getnames())) == len(tar.getnames()), "duplicate member")
            files = {f.name: tar.extractfile(f).read() for f in tar if f.isfile()}
        expected = {"result.json"}
        if case in BAD or case == "complete":
            expected.add("comparison.json")
        if case in BAD:
            expected.add("mutated.jsonl")
        require(set(files) == expected, case)
        for key, raw in files.items():
            require(sha(raw) + "  " + key in lines, key)
        data = json.loads(files["result.json"])
        if case == "preflight":
            require(data == {"exports": 263}, case)
            continue
        if case == "snapshots":
            require(data["counts"] == dict(solutions=180, rollbacks=83, mirrors=252, fallback=144)
                    and data["negative_pressure"] == dict(hll=[], hlld=[], signal=[]), case)
            continue
        r = json.loads(files["comparison.json"])
        c = (HERE / "candidates.jsonl").read_bytes()
        if case in BAD:
            key, reason = BAD[case]
            mutated = files["mutated.jsonl"]
            require(len(c.splitlines()) == len(mutated.splitlines()) == 263, case)
            changes = [json.loads(a)["case"] for a, b in zip(c.splitlines(), mutated.splitlines()) if a != b]
            require(changes == [key] and r["cases"][key]["failures"] == [reason], case)
            require(data["code"] == 1 and r["passed"] is False and r["failed_cases"] == [key], case)
            c = mutated
        else:
            require(data["code"] == 0 and r["passed"] is True and not r["failed_cases"], case)
            require(r["counts"] == dict(boost=120, rotation=150, candidates=263,
                                       positive_solutions=180, references=252), case)
            require(set(r["cases"]) == {json.loads(b)["case"] for b in c.splitlines()}, case)
            require(all(not v["failures"] for v in r["cases"].values()), case)
            metrics = [v for values in r["cases"].values() for v in values.get("metrics", {}).values()
                       if v.get("limit") is not None]
            require(all(0 <= Decimal(v["scaled"]) <= Decimal(v["limit"]) for v in metrics), case)
            width = r["worst_scaled"]["root.pressure_width"]
        require(data["hashes"] == r["hashes"] and r["hashes"]["binary"] == BINARY and
                r["hashes"]["references"] == sha((HERE / "references.jsonl").read_bytes()) and
                r["hashes"]["candidates"] == sha(c), case)
    print("All 263 exports matched, with 180 solutions and 83 byte-preserving rejections.")
    print("All 120 boost and 150 rotation checks passed. All four damaged streams were rejected.")
    print(f"The largest scaled pressure bracket width was {Decimal(width['scaled']):.5E} "
          f"against {Decimal(width['limit']):.0E}.")


if __name__ == "__main__":
    if len(sys.argv) == 2:
        rows = collect(Path(sys.argv[1]))
        verify(rows)
        with lzma.open(ARCHIVE, "xt", preset=4) as archive:
            json.dump(rows, archive, sort_keys=True)
    else:
        verify(json.loads(lzma.decompress(ARCHIVE.read_bytes())))
