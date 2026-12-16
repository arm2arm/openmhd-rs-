"""Collect and check the per-rank clipping reviews for one drift."""
import json
from pathlib import Path
import sys

import flux_moments
from incident_vertices import require, sha
import review_rows


def verify(record):
    previous = flux_moments.verify(record)
    _, n, _, _ = record["shape"]
    owned = [r[0] for r in record["ranks"]]
    clips = [r[0] for r in record["paired"]]
    require(all((row[2], row[6]) == (216*n**3, 0) for row in record["paired"]),
            "logical moment bytes or ghost retry")
    review_rows.verify(n**3, owned, clips, record["reviews"])
    return previous


def collect(folder, mode, n, size, workers, job, expected_nodes):
    rows, binding, nodes, paired = [], [], {}, []
    polygons, tensors, reviews = [], [], []
    for rank in range(size):
        stem = folder/f"rank-{rank}"
        log = stem.with_suffix(".log").read_text().splitlines()
        info, = [json.loads(v[8:]) for v in log if v.startswith("binding ")]
        binding.append([nodes.setdefault(info["node"], len(nodes)), info["cpus"]])
        lines = stem.with_suffix(".txt").read_text().splitlines()
        fields, = [v.split() for v in lines if v.startswith("DRIFT ")]
        require(fields[:5] == ["DRIFT", mode, str(n), str(workers), str(rank)], "rank")
        rows.append(list(map(int, fields[5:])))
        counts, = [v.split() for v in lines if v.startswith("POLYGONS ")]
        require(counts[1] == str(rank), "resident rank")
        polygons.append(list(map(int, counts[2:])))
        delivery, = [v.split() for v in lines if v.startswith("TENSORS ")]
        require(delivery[1] == str(rank), "moment rank")
        tensors.append(list(map(int, delivery[2:])))
        result, = [v.split() for v in lines if v.startswith("REVIEWS ")]
        require(result[1] == str(rank), "review rank")
        reviews.append(list(map(int, result[2:])))
        pair, = [v.split() for v in lines if v.startswith("PAIRED ")]
        require(pair[1] == str(rank), "paired rank")
        paired.append(list(map(int, pair[2:])))
    record = dict(reviews=reviews, tensors=tensors, paired=paired, nodes=expected_nodes, polygons=polygons,
                  shape=[mode, n, size, workers], ranks=rows, binding=binding, job=job,
                  source=Path("revision").read_text().strip(), binary=sha("drift-sites"),
                  affinity=sha("affinity.py"), script=sha("clip_review.sh"), audit=sha("clip_review.py"))
    print("verified clipping reviews", mode, *verify(record), max(r[0] for r in tensors), sum(r[2] for r in tensors))
    with (folder/"record.json").open("x") as f:
        json.dump(record, f, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    collect(Path(sys.argv[1]), sys.argv[2], *map(int, sys.argv[3:]))
