"""Audit serialized pending and final states across driver builds."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from audit import require
from halo.check_images import state


def compare(previous, current):
    now = json.loads((current / "run.json").read_bytes())
    tags = ("prefix", "serial") if "prefix" in now["runs"] else ("serial",)
    records, report = {}, {}
    for folder in (previous, current):
        run = json.loads((folder / "run.json").read_bytes())
        group = "runs" if "runs" in run else "segments"
        key = str(run["job"])
        require(key not in report, "duplicate job")
        entry = report[key] = {}
        for tag in tags:
            data = (folder / tag).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            require(digest == run[group][tag]["checkpoint"], "unexpected native image")
            body, source_id = state(data, run["binary"])
            require(entry.setdefault("source_id", source_id) == source_id, "source changed")
            require(records.setdefault(tag, body) == body, f"{key} {tag} state differs")
            entry[tag] = dict(file=digest, compared_bytes=len(body),
                              sha256=hashlib.sha256(body).hexdigest())
    return report


if __name__ == "__main__":
    paths = map(Path, sys.argv[1:])
    report = {}
    for previous, current in zip(paths, paths, strict=True):
        pair = compare(previous, current)
        require(not report.keys() & pair.keys(), "repeated comparison")
        report.update(pair)
    require(report, "provide pairs of previous and current directories")
    print(json.dumps(report, indent=2, sort_keys=True))
