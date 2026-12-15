"""Audit the two-node ordered-mean comparisons against their own serial build."""
import gzip
import json
import math
import unittest

from compact_run import require, sha
from mean_rows import census, compare
from owner_histories import check_trajectory, totals
from test_field_mean import DATA, SOURCE

BINARY = "04df328a83ac212dbdead18a8b8f3ffb7dab0366c9db7770519bb5e07e7c4e8b"
CHECKPOINT = "e7b5619ee6ba6dba3aae763cc2f3ddac000944d5c2fec3be7c11e675c09e863f"
# Pinned at runner revision 16b6f7455a09cae1df663f72904453837fcdb179.
RUNNER = "e0ce69c906fbd7353a3eb017a0397a0a2dfe177235c994540354fcd339ebb1bf"
ROWS = "fa097aa0f97c23c5bbbbbca61c5b6db38233d6c1352819e19d4ed8feef17f783"
SCIENCE = "ce914337c0f7139a65c8851faf4ea9c5613bb63bec8534151bcc1277134a6c0b"
AFFINITY = "4708009147c30a053045527737d739bced9e4e5d3f850135b691572b2e59b8de"
JOBS = (4852, 4854, 4856)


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


def audit(reports):
    require(tuple(r["job"] for r in reports) == JOBS, "job inventory")
    baseline = reports[0]
    reference, endpoints = {}, {}
    for report, size in zip(reports, (1, 4, 8), strict=True):
        serial = size == 1
        workers = 2 if size == 4 else 1
        require(report["source"] == SOURCE and report["binary"] == BINARY and report["side"] == 16,
                "solver identity")
        require(report["runner"] == RUNNER
                and report["witness"] == ROWS
                and report["reference_code"] == SCIENCE
                and report["affinity"] == AFFINITY
                and report["toolchain"] == baseline["toolchain"], "changed build or runner")
        require(report.get("reference") == (None if serial else JOBS[0]), "reference job")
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
            require(doc["case"] == case and doc["checkpoint"] == CHECKPOINT, "case or image")
            require(0 < doc["seconds"] < math.inf, "timing")
            check_trajectory(doc, 16, not serial, reference, endpoints)
            order = placement(doc)
            require(positions is None or positions == order, "changed affinity")
            positions = order
            if not serial:
                require(doc["rows"] == census(doc), "altered census")
                require(doc["received"] == totals(doc["ranks"])[0], "receive count")
                for record in doc["ranks"]:
                    cost, = [s.split() for s in record["diagnostics"] if s.startswith("COST ")]
                    require(0 < float(cost[2]) <= doc["seconds"] and int(cost[3]) > 0, "time or peak")
        if not serial:
            for i in range(3):
                old, new = runs[f"control{i}"], runs[f"trial{i}"]
                require(old["rows"]["max_rows"] == 4096, "control collector")
                compare(old["rows"], new["rows"], size, old["received"], new["received"])


class MeanTiming(unittest.TestCase):
    def setUp(self):
        path = DATA/"slurm.json.gz"
        self.assertEqual(sha(path), "aa84199c5376b4f99c44266691f3128330308cfbe1b0f43f626c12cb65bc224a")
        self.reports = json.loads(gzip.decompress(path.read_bytes()))

    def test_native_reference_and_repeats(self):
        audit(self.reports)

    def test_wrong_parent(self):
        self.reports[2]["reference"] = JOBS[1]
        with self.assertRaisesRegex(ValueError, "reference job"):
            audit(self.reports)

    def test_wrong_order(self):
        runs = self.reports[1]["runs"]
        runs["control0"] = runs.pop("control0")
        with self.assertRaisesRegex(ValueError, "pair order"):
            audit(self.reports)

    def test_overlapping_workers(self):
        ranks = self.reports[1]["runs"]["control0"]["ranks"]
        ranks[1]["cpus"] = ranks[0]["cpus"]
        with self.assertRaisesRegex(ValueError, "affinity overlap"):
            audit(self.reports)

    def test_missing_phase(self):
        rank = self.reports[1]["runs"]["trial1"]["ranks"][0]
        rank["diagnostics"].remove(next(s for s in rank["diagnostics"] if s.startswith("PHASE ")))
        with self.assertRaisesRegex(ValueError, "missing phase"):
            audit(self.reports)

    def test_stale_field_summary(self):
        self.reports[2]["runs"]["trial2"]["rows"]["max_rows"] += 1
        with self.assertRaisesRegex(ValueError, "altered census"):
            audit(self.reports)

    def test_wrong_receive_count(self):
        self.reports[1]["runs"]["control2"]["received"] -= 1
        with self.assertRaisesRegex(ValueError, "receive count"):
            audit(self.reports)

    def test_short_control(self):
        self.reports[1]["runs"]["control2"]["ranks"][1]["trace"].pop()
        with self.assertRaisesRegex(ValueError, "tick count"):
            audit(self.reports)


if __name__ == "__main__":
    unittest.main()
