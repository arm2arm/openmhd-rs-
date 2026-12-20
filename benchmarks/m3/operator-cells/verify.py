"""Verify retained projected cell counts and the existing paired MPI controls."""
import hashlib
from importlib import import_module
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "benchmarks/m3"))
rings = import_module("accepted-rings.verify")
require = rings.require

CONTROL = "a1521101f3ee393f661dfc8dac5eb351c8c4e229"
SHARED = "c47485758183b87123c7df8ea2e09611623f50d9"
ARCHIVE = ROOT / "tests/reference/m3_operator_cells" / SHARED[:10] / "openmpi.tar.xz"
SHA = "5f98a0bd702f24f3ff7d976dded9833cb10c12562099ddb15aed0304bce6b6f3"


def cell_counts(log, side, prefix):
    ticks = range(1, 3 if prefix else 15)
    openings = [] if prefix else [3, 7, 11]
    for key, steps in (("OPCELLS", ticks), ("OPENCELLS", openings)):
        rows = [list(map(int, row)) for row in log.get(key, [])]
        require(rows == [[step, side**3, 0, 72, 1] for step in steps],
                "missing, stale or materialized cell view")
    return len(ticks) + len(openings)


def verify(archive):
    require(hashlib.sha256(archive.read_bytes()).hexdigest() == SHA, "archive checksum")
    with tarfile.open(archive, "r:xz") as bundle:
        data = {m.name: bundle.extractfile(m).read() for m in bundle}
    meta = json.loads(data["manifest.json"])
    require(meta["control"]["source"] == CONTROL and meta["packed"]["source"] == SHARED, "source")
    jobs = [job["job"] for build in meta.values() for job in build["jobs"].values()]
    require(len(jobs) == len(set(jobs)) == 13, "job coverage")
    require(len(meta["packed"]["jobs"]["fault4"]["nodes"]) == 4, "fault rank count")
    for rank in range(4):
        lines = data[f"packed/fault4/{rank}.txt"].decode().splitlines()
        require(len(lines) == 13 and all(line.split()[1] == str(rank) for line in lines)
                and f"SLOPEFAULTS {rank} finite missing close opening rollback retry" in lines
                and lines[1].startswith(f"STENCILFAULTS {rank} gas potential limit rank flow retry ")
                and lines[1].endswith(" 20 537")
                and f"LLOYDFAULTS {rank} checksum missing owner generation receipt witness rollback retry"
                in lines, "fault receipts")
    for side in (4, 8):
        old_history, old, baseline = rings.case(data, meta, "control", side)
        history, new, pairs = rings.case(data, meta, "packed", side)
        require(history == old_history and pairs == baseline, "changed work, traffic or physics")
        images = {mode: rings.compare(data[f"control/{mode}{side}/checkpoint"],
                                      data[f"packed/{mode}{side}/checkpoint"],
                                      meta["control"]["binary"], meta["packed"]["binary"])
                  for mode in ("serial", "prefix", "restart")}
        checks = 0
        for mode, ranks, ticks in (("prefix", 2, 2), ("restart", side, 14)):
            for rank in range(ranks):
                log = rings.trace(data, f"packed/{mode}{side}", rank, ticks)
                checks += cell_counts(log, side, mode == "prefix")
        yield dict(side=side, control=old, shared=new, matching_bytes=images,
                   checked_views=checks, projected_bytes=[side**3 * 72, 0])


if __name__ == "__main__":
    print(json.dumps(list(verify(ARCHIVE)), allow_nan=False, indent=2))
