"""Verify the later timed-output controls separately from the original release."""
import io
import json
from pathlib import Path
import sys
import tarfile

from compare import configurations, digest, emit, replay, require

ROOT = Path(__file__).resolve().parent
HERE = ROOT/"output"


def compare():
    controls = json.loads((HERE/"controls.json").read_bytes())
    manifest = json.loads((HERE/"cases.json").read_bytes())
    revision = manifest["revision"]
    for build in controls["builds"]:
        require(build["source"] == revision and build["workflow"]["status"] == "finished"
                and all(c["status"] == c["warnings"] == 0 for c in build["commands"]), "build")
    tests = controls["tests"]
    require(len(tests) == len({t["name"] for t in tests}) == 34, "Rust inventory")
    for test in tests:
        log = test["transcript"]
        require(test["workflow"]["status"] == "finished" and digest(log.encode()) == test["log"]
                and "test "+test["name"]+" ... " in log and "1 passed; 0 failed" in log,
                test["name"])
    require({t["name"] for t in tests} >= {"timed_endpoint_saves_gas_and_field",
            "stellar_samples_refuse_placeholder_fields"}, "output controls")
    physical = {}
    for case, ranks, messages in (("continuous", [3], ["COMPLETE"]), ("timed", [2, 3], ["STOPPED", "COMPLETE"])):
        entry = controls["deadline"][case]
        raw = emit(entry["record"])
        rec = entry["record"]
        require(entry["workflow"]["status"] == "finished" and digest(raw) == entry["result"]
                and rec["passed"] and digest(emit(rec["plan"])) == rec["plan_sha256"]
                and rec["plan"]["source"] == revision and rec["plan"]["binary"]["raw"] == manifest["binary"]
                and rec["plan"]["case"] == case, case+" binding")
        require([c["message"] for c in rec["calls"]] == messages and
                [c["ranks"] for c in rec["calls"]] == [list(range(n)) for n in ranks]
                and all(c["status"] == 0 for c in rec["calls"]), case+" execution")
        state = entry["state"]
        require(digest(emit(state)) == rec["physical"], case+" state")
        # Commit 08ec32263 dropped the retry count instead of the elapsed
        # seconds. Recover the complete measurement from each original job.
        script = rec["plan"]["inputs"]["run.py"]
        rows = [line.split() for line in entry["history"].splitlines()]
        require(len(rows) == 3 and all(len(row) == 26 for row in rows), "original samples")
        corrected = [row[:12]+row[13:] for row in rows]
        if script == "9ffcb894c1e7d6ba90c8afc38bb67d96a129217aa276f791d86f5d4bb839f718":
            require(state["history"] == [row[:2]+row[3:] for row in rows], "original extraction")
        else:
            require(script == digest((ROOT/"deadline.py").read_bytes())
                    and state["history"] == corrected, "corrected extraction")
        physical[case] = dict(state, history=corrected)
    require(physical["timed"] == physical["continuous"], "changed timed endpoint")
    latest = replay(manifest, HERE/"records.tar.xz")
    first = replay(json.loads((ROOT/"cases.json").read_bytes()), ROOT/"records.tar.xz")
    require(emit(first) == (ROOT/"comparison.json").read_bytes(), "changed original")
    changed = {}
    with tarfile.open(ROOT/"records.tar.xz", "r:xz") as a, tarfile.open(HERE/"records.tar.xz", "r:xz") as b:
        for case, _ in configurations():
            old, new = (json.loads(f.extractfile(case+".bin").read()) for f in (a, b))
            fields = sorted(k for k in old.keys() | new.keys() if k not in old or k not in new or old[k] != new[k])
            if fields:
                changed[case] = fields
    return dict(revision=revision, binary=manifest["binary"], original=first["revision"],
                exact=latest["summary"]["exact"], changed=changed,
                guards=latest["guards"], timed_endpoint=physical["timed"])


def main():
    archive = HERE/"records.tar.xz"
    output = HERE/"comparison.json"
    if sys.argv[1:] == ["--collect"]:
        with tarfile.open(archive, "w:xz", preset=4) as bundle:
            for case, _ in sorted(configurations()):
                for suffix in (".json", ".bin"):
                    name = case+suffix
                    data = (HERE/name).read_bytes()
                    item = tarfile.TarInfo(name)
                    item.size = len(data)
                    bundle.addfile(item, io.BytesIO(data))
        output.write_bytes(emit(compare()))
    else:
        require(len(sys.argv) == 1, "usage")
        receipt = json.loads((HERE/"receipt.json").read_bytes())
        require(receipt["workflow"]["status"] == "finished", "reduction workflow")
        files = ("output.py", "compare.py", "deadline.py", "output/cases.json", "output/controls.json",
                 "output/records.tar.xz", "output/comparison.json", "records.tar.xz", "cases.json")
        require(receipt["files"] == {f: digest((ROOT/f).read_bytes()) for f in files}, "evidence digests")
    require(emit(compare()) == output.read_bytes(), "replay")
    print("BUNDLE", digest(archive.read_bytes()))
    print("RESULT", digest(output.read_bytes()))


if __name__ == "__main__":
    main()
