"""Audit only the recorded 44-run snapshot. The full comparison uses catalogue.py."""
import gzip
import json

from catalogue import CASES, DATA, FILES, HERE, require, sha, summary, verify_record


def audit():
    root = DATA/"interim"
    meta = json.loads((root/"checks.json").read_bytes())
    missing = {"drift-constant-g8p16-sub2", "drift-spectral-g8p8-sub2"}
    require(meta["status"] == "interim" and meta["missing"] == sorted(missing), "interim scope")
    scripts = (*FILES, "catalogue.py", "test_catalogue.py")
    require(meta["scripts"] == {p: sha((HERE/p).read_bytes()) for p in scripts}, "source digests")
    data = gzip.decompress((root/"reports.json.gz").read_bytes())
    require(sha(data) == meta["reports"], "report checksum")
    records = json.loads(data)
    expected = {f"{case}-{n}" for case in CASES if case not in missing for n in (1, 2)}
    require(set(records) == expected and len(records) == meta["cases"] == 44, "interim coverage")
    for case in CASES:
        if case in missing:
            continue
        previous = None
        for n in (1, 2):
            key = f"{case}-{n}"
            previous = verify_record(key, records[key], meta, previous)
            require(previous["entropy_decreases"] == 0, "entropy decrease")
    intervals = sum(len(v["report"]["intervals"]) for v in records.values())
    require(intervals == meta["intervals"] == 132, "interim interval count")
    table = (root/"progress.csv").read_bytes()
    require(sha(table) == meta["csv"] and summary(records) == table, "table")
    # Reconstruct the original header to prove that all reported rows and
    # their ordering still match the sealed REANA export.
    require(table.startswith(b"mesh_motion,") and
            sha(table.removeprefix(b"mesh_")) == meta["original_export"]["csv"], "changed measurements")
    require(sha((root/"summary.txt").read_bytes()) == meta["summary"], "replay summary")
    print("Interim only, 44 of 48 trajectories,", intervals, "intervals")


if __name__ == "__main__":
    audit()
