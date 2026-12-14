"""Audit serialized pending and final states across driver builds."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from audit import require
from halo.check_images import state


def compare(previous, current):
    records, report = {}, {}
    for folder, group in ((previous, "segments"), (current, "runs")):
        run = json.loads((folder / "run.json").read_bytes())
        key = str(run["job"])
        require(key not in report, "duplicate job")
        entry = report[key] = {}
        for tag in ("prefix", "serial"):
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
    print(json.dumps(compare(*map(Path, sys.argv[1:])), indent=2, sort_keys=True))
