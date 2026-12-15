"""Validate two-node Slurm comparisons of bounded, ordered reductions."""
import math

from compact_run import require
from owner_histories import check_trajectory, totals

ROWS = "fa097aa0f97c23c5bbbbbca61c5b6db38233d6c1352819e19d4ed8feef17f783"
SCIENCE = "ce914337c0f7139a65c8851faf4ea9c5613bb63bec8534151bcc1277134a6c0b"
AFFINITY = "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de"


def placement(doc):
    case = doc["case"]
    size, workers = case["ranks"], case["workers"]
    pins = set()
    order = []
    for rank, record in enumerate(doc["ranks"]):
        node, cpus = record["node"], record["cpus"]
        require(node == rank//max(1, size//2) and len(cpus) == workers, "placement")
        for cpu in cpus:
            require(type(cpu) is int and cpu >= 0 and (node, cpu) not in pins, "affinity overlap")
            pins.add((node, cpu))
        order.append((node, tuple(cpus)))
        phases = [line.split() for line in record["diagnostics"] if line.startswith("PHASE ")]
        require(len(phases) == (0 if size == 1 else 16), "missing phase")
        for tick, row in enumerate(phases, 1):
            require(len(row) == 12 and list(map(int, row[1:5])) == [rank, tick, workers, 4096]
                    and all(0 <= float(value) < math.inf for value in row[7:]), "phase clock or team")
    return order


def check_pairs(reports, jobs, source, binary, checkpoint, runner, review, extra=None, pair_check=None):
    """Enforce a pinned serial baseline and two alternating three-pair MPI plans."""
    require(tuple(r["job"] for r in reports) == jobs, "job inventory")
    baseline = reports[0]
    reference, endpoints = {}, {}
    for report, size in zip(reports, (1, 4, 8), strict=True):
        serial = size == 1
        workers = 2 if size == 4 else 1
        require(report["source"] == source and report["binary"] == binary and report["side"] == 16,
                "solver identity")
        require(report["runner"] == runner
                and report["witness"] == ROWS
                and report["reference_code"] == SCIENCE
                and report["affinity"] == AFFINITY
                and report["toolchain"] == baseline["toolchain"], "changed build or runner")
        require(report.get("reference") == (None if serial else jobs[0]), "reference job")
        if extra is not None:
            require(all(report.get(k) == v for k, v in extra.items()), "extra witnesses")
        runs = report["runs"]
        expected = ["serial"] if serial else []
        if not serial:
            for i in range(3):
                pair = [f"control{i}", f"trial{i}"]
                expected.extend(pair if (size == 4) == (i % 2 == 0) else pair[::-1])
        require(list(runs) == expected, "pair order")
        positions = None
        for tag, doc in runs.items():
            case = dict(side=16, mode=tag.rstrip("012"), ranks=size, workers=workers)
            require(doc["case"] == case and doc["checkpoint"] == checkpoint, "case or image")
            require(0 < doc["seconds"] < math.inf, "timing")
            check_trajectory(doc, 16, not serial, reference, endpoints)
            order = placement(doc)
            require(positions is None or positions == order, "changed affinity")
            positions = order
            if not serial:
                require(doc["rows"] == review.census(doc), "altered census")
                require(doc["received"] == totals(doc["ranks"])[0], "receive count")
                for record in doc["ranks"]:
                    cost, = [s.split() for s in record["diagnostics"] if s.startswith("COST ")]
                    require(0 < float(cost[2]) <= doc["seconds"] and int(cost[3]) > 0, "time or peak")
        if not serial:
            for i in range(3):
                old, new = runs[f"control{i}"], runs[f"trial{i}"]
                require(old["rows"]["max_rows"] == 4096, "control collector")
                if pair_check:
                    pair_check(old, new)
                review.compare(old["rows"], new["rows"], size, old["received"], new["received"])
