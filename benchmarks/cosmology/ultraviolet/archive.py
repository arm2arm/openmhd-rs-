"""Copy verified compact REANA reports. Keep raw checkpoints on the execution system."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def package(base, section, dest):
    folder = base/("reduce-"+section)
    report = read(folder/"out/summary.json")
    cases = read(folder/"cases.json")
    assert report["section"] == section
    assert digest(folder/"cases.json") == report["cases"]
    assert digest(folder/"reduce.py") == report["source"]
    assert digest(folder/"out/evolution.csv") == report["csv"]
    assert digest(folder/"out/summary.json") in (folder/"logs.last").read_text()
    record = dict(reduction=read(folder/"done"), summary=digest(folder/"out/summary.json"),
                  temperatures={})
    assert record["reduction"]["status"] == "finished"
    for label, case in cases.items():
        name = label.removeprefix("low-")
        if name not in ("direct", "grid", "gridfine", "zero", "public", "fine"):
            continue
        path = base/label/"temperature"
        diag = path/"out/temperature.json"
        data = read(diag)
        assert data["case"] == label and data["receipt"] == case["receipt_sha256"]
        assert data["checkpoint"] == report["summaries"][name]["checkpoint"]
        assert data["source"] == digest(path/"diagnose.py")
        assert digest(diag) in (path/"logs.last").read_text()
        job = read(path/"done")
        assert job["status"] == "finished"
        record["temperatures"][label] = dict(run=job, sha256=digest(diag), data=data)
    assert len(record["temperatures"]) == 3
    dest.mkdir(parents=True, exist_ok=False)
    for path in [folder/"cases.json", folder/"out/summary.json", folder/"out/evolution.csv"]:
        shutil.copyfile(path, dest/path.name)
    (dest/"measurements.json").write_text(json.dumps(record, indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    package(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
