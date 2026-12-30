"""Reconcile archived REANA receipts against the original MPI histories."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re

import case
from case import require

HERE = Path(__file__).resolve().parent
FIRST = "ef006c8c52f8e7f1f1fa88c44445b9ea8b81b144"
FINAL = "00dab74a5df337dd043deb37e9db3ea2d4d1b5f9"
SOLVER = {
    FIRST: "f001fae5ce3a41e3023e765cebbc7c84dc552e03825e54a56ea30c1f07e8590e",
    FINAL: "5cd4a41a0e9f68054e5528378ecba1c0df039610ec9ac36cb96897370833a543",
}


def digest(data):
    return sha256(data).hexdigest()


def line(text, prefix):
    records = [s[len(prefix):] for s in text.splitlines() if s.startswith(prefix)]
    require(len(records) == 1, prefix + "record count")
    return json.loads(records[0])


def verify(key, job, wind, source):
    failed = source == FIRST and key == "parent3"
    n = int(key[-1])
    paths = case.fixture(key)
    kind = {"thermal3": "j", "shared1": "s", "retired1": "r"}.get(key, "w")
    name = f"om26-ra30{source[:9]}{kind}{n}-{key}.1"
    require(job["name"] == name and job["source"] == source, "source or job " + key)
    require((job["cpu"], job["threads"], job["memory"]) == (n, 1, "4Gi"), "resources")
    require(job["args"] == ["timeout", "420", "python3", "-B", "case.py", key], "case")
    inputs = job["inputs"]
    require(inputs["solver"] == SOLVER[source] and inputs["case.py"] == digest((HERE / "case.py").read_bytes()),
            "binary or launcher")
    receipt = job["receipt"].splitlines()
    require(all(f"{sha}  {path}" in receipt for path, sha in inputs.items()), "input checksums")
    text = job["progress"]
    require(receipt[-2:] == [f"status {int(failed)}", job["output_sha256"] + "  progress"],
            "runner exit")
    if failed:
        # Keep the original receipt digest and a separate digest for the
        # traceback with private workspace paths removed.
        require(job["redacted_sha256"] == digest(text.encode()), "redacted progress")
        require(text.endswith("ValueError: missing refusal\n"), "original diagnostic failure")
    else:
        require(job["output_sha256"] == digest(text.encode()), "progress")
        require(text.splitlines()[-1] == "verified " + key, "incomplete run " + key)
    require(line(text, "COMMAND ") == case.command(key), "command")
    archives = []
    for path, label in zip(paths, ("initial.xz", "reference.xz")):
        archive = wind / Path(path).name if path.startswith("wind-mpi/") else HERE.parent / path
        blob = archive.read_bytes()
        require(inputs[label] == digest(blob), label)
        archives.append(case.unpack(blob))
    prepared = case.prepare(key, *archives)
    before, after = line(text, "BEFORE "), line(text, "AFTER ")
    require(case.hashes(prepared) == before, "prepared files " + key)
    if key in case.REFUSE:
        log = text.split("Traceback (most recent call last):")[0]
        require(line(text, "EXIT ") != 0, "missing refusal")
        require(("invalid MPI source history" in log) != failed, "refusal diagnostic")
        if key == "parent3" and not failed:
            require("invalid MPI source history on rank 1: duplicate or mismatched birth" in log,
                    "changed parent diagnostic")
    else:
        require(line(text, "EXIT ") == 0, "MPI solver exit")
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI completion")
    if key in case.EXTEND:
        expected = case.hashes(archives[1])
        snapshot = "a-0.0100002.bin" if key == "shared1" else "a-0.010101.bin"
        require(set(after) == set(expected) | {snapshot}, "new files")
        require(after[snapshot] == expected["restart.bin"], "snapshot changed")
        require(all(after[k] == sha for k, sha in expected.items() if k != "history.tsv"),
                "changed source history or checkpoint")
    else:
        require(before == after, "input changed on rejection or no-op")
    return dict(name=name, exit=line(text, "EXIT "), files=len(after),
                changed=sorted(k for k in after if after[k] != before.get(k)))


def report(wind, source):
    filename = "receipts.json" if source == FINAL else "first-attempt.json"
    records = json.loads((HERE / filename).read_bytes())
    require(set(records) == case.CASES, "control matrix")
    for item in ("source", "image_sha256"):
        require(len({job[item] for job in records.values()}) == 1, "mixed " + item)
    require(len({job["inputs"]["mpi.tar"] for job in records.values()}) == 1, "mixed MPI")
    return {key: verify(key, job, wind, source) for key, job in sorted(records.items())}


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--wind", type=Path, default=HERE.parent / "wind-mpi" / "evidence")
    wind = parser.parse_args().wind
    report(wind, FIRST)
    print(json.dumps(dict(first_attempt_failed=["parent3"], final=report(wind, FINAL)),
                     sort_keys=True, indent=2))
