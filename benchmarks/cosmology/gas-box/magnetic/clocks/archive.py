"""Verify the build and test receipts and keep the small public evidence files."""
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
UV = HERE.parents[2]/"ultraviolet"
sys.path.insert(0, str(UV))
from collect import collect, digest, job, read
from stage import SUITES
from stage_checks import FIELD


def check(ok, label):
    if not ok:
        raise ValueError(label)


def receipt(folder, path):
    run = job(folder)
    name = (folder/"intent").read_text().strip()
    check(run["status"] == "finished" and run["name"] == name, name)
    check(digest(path) in (folder/"logs.last").read_text(), name+" output")
    return dict(run=run, receipt_sha256=digest(path))


def preflight(folder, revision):
    path = folder/"out/build.json"
    data = read(path)
    plan = read(folder/"build-input.json")
    check(data["status"] == "finished" and data["revision"] == revision == plan["source_revision"]
          and data["input_sha256"] == digest(folder/"build-input.json"), "manifest check")
    commands = data["commands"]
    check([c["argv"][1] for c in commands] == ["fmt", "clippy", "test"]
          and all(c["status"] == 0 for c in commands)
          and "--no-run" in commands[2]["argv"] and data["test_programs"] > 0, "preflight commands")
    for step in commands[1:]:
        check(step["sha256"] == digest(folder/"out"/step["log"]), step["log"])
    return dict(data, **receipt(folder, path), profile=plan["profile"])


def verify(base, dest):
    builds = {key: collect(base, key) for key in ("root", "mpi")}
    revision = builds["root"]["revision"]
    check(builds["mpi"]["revision"] == revision, "build sources")
    manifests = {key: preflight(base/"preflight"/key, revision) for key in builds}
    expected = {}
    for key, prefix in (("blocks", "blocks"), ("magnetic", "magnetic"),
                        ("tests", "unit"), ("cooling", "lookup")):
        check(builds["root"]["methods"][key] == SUITES[key], key)
        for index, name in enumerate(SUITES[key]):
            expected[f"{prefix}-{index}"] = ("root", key, name)
    for key, field in FIELD.items():
        for label in (*field, "mpi-resume" if key == "mpi" else "serial-resume"):
            expected[label] = (key, "solver", None)
    records = {}
    for label, (key, binary, method) in expected.items():
        folder = base/label
        path = folder/"out/result.json"
        report = read(path)
        plan = read(folder/"plan.json")
        check(plan == report["plan"] and digest(folder/"plan.json") == report["plan_sha256"]
              and plan["revision"] == revision and plan["build"] == builds[key]["plan"]
              and plan["binary"] == builds[key][binary], label+" program")
        check(all(digest(folder/f) == sha for f, sha in plan["inputs"].items()), label+" inputs")
        check(report["passed"] and digest(folder/"out/progress") == report["progress"]
              and plan.get("test") == method and plan.get("case", plan.get("label")) == label,
              label+" result")
        commands = report["commands"]
        check(commands and all((c["status"] != 0) == bool(c["rejection"]) for c in commands),
              label+" exit status")
        if method:
            check(len(commands) == 1 and commands[0]["args"][1:3] == ["--exact", method],
                  label+" test identity")
            report["test_stdout"] = (folder/"out/progress").read_bytes().decode("utf-8")
        else:
            check(plan["ranks"] == (2 if key == "mpi" else 1), label+" ranks")
        records[label] = dict(report, **receipt(folder, path))
    check(len(records) == 29, "case inventory")
    dest.mkdir(parents=True, exist_ok=True)
    for label, row in records.items():
        if label.startswith("magnetic-") or label in ("blocks-0", "blocks-3", "blocks-4"):
            (dest/(label+".txt")).write_text(row["test_stdout"].strip()+"\n")
    data = dict(builds=builds, workspace=manifests, results=records)
    (dest/"receipts.json").write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", len(records), "cases", revision)


if __name__ == "__main__":
    verify(Path(sys.argv[1]), Path(sys.argv[2]))
