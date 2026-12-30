"""Report #557 retained, temporary and output memory from #553 rank captures.

Use on one instrumented first-interval directory. This is a storage audit
only. The original #553 control reducer still requires replicated arrays.
"""
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "m2/shared-solve/profile"))
from capture import sha
from records import STEPS, add, integer, require
from reduce import placement, read


def capacities(raw, rank, size, n):
    wp = [line for line in raw.splitlines(keepends=True) if line.startswith(b"WP ")]
    require(wp and wp[-1].decode().split() == ["WP", "end", str(rank), str(size),
            sha(b"".join(wp[:-1]))], "incomplete rank trace")
    windows = [{} for _ in range(14)]
    for line in wp[:-1]:
        _, kind, index, *rest = line.decode().split()
        w = integer(index)
        require(w < len(windows), "unexpected window")
        if kind == "peak":
            name, value = rest
            add(windows[w], name, integer(value))

    total = n**3
    own = n**2 * ((rank + 1) * n // size - rank * n // size)
    for w in STEPS:
        m = windows[w]
        require(m["mesh_owned"] == m["projection_owned"] == own
                and m["mesh_resident"] == total and m["iterations"] > 0
                and 0 < m["face_producers"] <= m["incident_faces"]
                and m["incident_faces"] <= m["faces"] <= m["faces_global"]
                and m["field_ghosts"] + own < total + int(size == 1),
                "invalid owner counts")
        require(not {"full.state", "full.field", "full.primitives", "full.history",
                     "tmp.full.output_state"}.intersection(m), "full state in step")
        for key, width in {"owned.state": 72, "owned.field": 24, "owned.primitives": 64,
                           "owned.averages": 64, "owned.raw": 24, "owned.chi": 8,
                           "owned.defect": 24, "trial.corrected": 72, "trial.predictor": 72,
                           "trial.increment": 24, "trial.target": 24}.items():
            require(own * width <= m[key] < (total + int(size == 1)) * width,
                    f"unexpected capacity for {key}")
        require(m["owned.history"] == min(4, 2 * (w - 2)) * 48 * own,
                "unexpected projection history")
    require(windows[12]["tmp.full.output_state"] == 72 * total
            and windows[13]["tmp.full.checkpoint"] > 352 * total, "missing full output")
    return windows


def inventory(directory, n, size):
    require((n == 16 and size in (1, 2, 3)) or
            (n in (64, 128) and size in (16, 32)), "unregistered case")
    metadata = [read(directory / f"{r}.json") for r in range(size)]
    placement(metadata, n)
    totals = Counter()
    ranks = []
    for r, item in enumerate(metadata):
        raw = (directory / f"{r}.log").read_bytes()
        require(item["log"] == sha(raw), "wrong rank log")
        totals[item["host"]] += item["rss"]
        windows = capacities(raw, r, size, n)
        ranks.append(dict(rank=r, host=item["host"], rss=item["rss"],
                          steps=[windows[w] for w in STEPS], output=windows[12:]))
    for i in range(len(STEPS)):
        rows = [r["steps"][i] for r in ranks]
        total = sum(row["endpoint_producers"] for row in rows)
        require(total > 0 and all(row["endpoint_faces"] == total for row in rows),
                "endpoint face coverage")
    rss = [item["rss"] for item in metadata]
    return dict(ranks=ranks, mean_rss=statistics.mean(rss), max_rss=max(rss),
                node_peak_sum=dict(totals), worst_node_upper=max(totals.values()))


if __name__ == "__main__":
    root, side, processes = sys.argv[1:]
    print(json.dumps(inventory(Path(root), int(side), int(processes)), indent=2))
