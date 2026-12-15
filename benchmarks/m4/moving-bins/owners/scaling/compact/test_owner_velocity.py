"""Replay both geometry encodings, serial states and cross-layout restart."""
import gzip
import json
import math
from pathlib import Path
import re
import unittest

from dyadic import LLOYD_SOURCE, require, sha

HERE = Path(__file__).resolve().parent
DATA = (HERE / "../../../../../../tests/reference/m3_owner_lloyd").resolve() / LLOYD_SOURCE[:10]
BINARY = "7c40212e5216cb6db22536e9cca6153481d6f9bfb5f0dea9b60e29124f3ba30b"
RUNNER = "cb0062aa469db5a434d67f9e7b12117b0529e03cb754b0fed8ca0d6afa2f14d4"
CASES = (
    ("serial", False, 1, 1), ("serial", True, 1, 1),
    ("control", False, 4, 2), ("trial", False, 4, 2), ("trial", True, 4, 2),
    ("prefix", False, 2, 1), ("restart", False, 4, 2), ("trial", False, 8, 1),
)


def totals(ranks):
    received = 0
    exchanges = []
    for rank, record in enumerate(ranks):
        lines = record["diagnostics"]
        cost, = [v.split() for v in lines if v.startswith("COST ")]
        require(len(cost) == 6 and cost[1] == str(rank) and int(cost[5]) >= 0, "COST")
        received += int(cost[5])
        exchanges.append([v for v in lines if v.startswith("LLOYD ")])
    return received, exchanges


def check(records):
    require(len(records) == len(CASES), "case matrix")
    jobs = set()
    reference = {}
    endpoints = {}
    for mode, wave, size, workers in CASES:
        name = f"{mode}-{'wave' if wave else 'gas'}-r{size}-t{workers}"
        doc = records[name]
        case = doc["case"]
        require((case["mode"], case["wave"], case["ranks"], case["workers"]) ==
                (mode, wave, size, workers), "shape")
        require(case["source"] == LLOYD_SOURCE and case["binary"] == BINARY
                and case["runner"] == RUNNER, "source or executable")
        require(all(re.fullmatch("[0-9a-f]{64}", doc[key]) for key in
                    ("workflow", "receipt", "checkpoint")) and doc["workflow"] not in jobs, "ID")
        jobs.add(doc["workflow"])
        require(len(doc["ranks"]) == size, "rank inventory")
        offset = 2 if mode == "restart" else 0
        count = {"prefix": 2, "restart": 14}.get(mode, 16)
        active = mode not in ("serial", "control")
        pending = total = 0
        counts = [[0] * 5 for _ in range(count)]
        for rank, record in enumerate(doc["ranks"]):
            rows = [s.split() for s in record["trace"]]
            if mode == "restart":
                resume = rows.pop(0)
                require(resume[:2] == ["RESUME", str(rank)] and
                        resume[4:] == ["0"] * 3 and case["parent"] == endpoints["prefix-gas-r2-t1"], "restart parent")
                total += int(resume[2])
                pending += int(resume[3])
            diag = record["diagnostics"]
            pred = [s.split() for s in diag if s.startswith("PREDICTED ")]
            div = [s.split() for s in diag if s.startswith("DIVB ")]
            require(len(rows) == count and len(pred) == (count if active else 0), "tick count")
            require(len(div) == (4 if wave else 0), "divergence coverage")
            for j, row in enumerate(rows, 1):
                require(len(row) == 20 and row[:3] == ["TICK", str(rank), str(j)]
                        and float(row[8]) == (j/8192 if wave else (j+offset)*2.**-23)
                        and all(0 < float(v) < math.inf for v in row[14:16])
                        and 0 <= float(row[16]) <= 1e-12 and 0 <= float(row[17]) <= 1e-10
                        and 0 <= float(row[18]) <= 1e-9 and re.fullmatch("[0-9a-f]{64}", row[19]),
                        "invalid state, clock or budget")
                cells, waiting, sent, received, outbound = map(int, row[3:8])
                require(0 <= waiting <= cells and 0 <= outbound <= sent and received >= 0,
                        "ownership counters")
                for i, value in enumerate((cells, waiting, sent, received, outbound)):
                    counts[j-1][i] += value
                if active:
                    expected = [2, 64, 0] if not wave and (j+offset) % 4 == 1 else [0]*3
                    require(pred[j-1][:3] == ["PREDICTED", str(rank), str(j)]
                            and list(map(int, pred[j-1][3:])) == expected, "prediction inventory")
            for j, row in enumerate(div, 1):
                require(len(row) == 15 and row[1:3] == [str(rank), str(j*4)]
                        and float(row[3]) == j/2048 and row[4] == "512"
                        and all(math.isfinite(float(x)) for x in row[5:14])
                        and re.fullmatch("[a-f0-9]{64}", row[14]), "divergence report")
            history = [r[8:] for r in rows], [r[2:] for r in div]
            if mode == "serial":
                reference[wave] = history, counts
            (ticks, baseline), _ = reference[wave]
            require(history == (ticks[offset:offset+count], baseline), "serial disagreement")
            require(rows[-1][-1] == doc["checkpoint"], "file disagreement")
        for row, ref in zip(counts, reference[wave][1][offset:offset+count]):
            require(row[:2] == ref[:2] and row[2] == row[3], "lost cells or pending registers")
        if mode == "restart":
            require((total, pending) == (64, 32), "pending ledger")
        endpoints[name] = doc["checkpoint"]
    full, ordinary = totals(records["control-gas-r4-t2"]["ranks"])
    new, compact = totals(records["trial-gas-r4-t2"]["ranks"])
    require(ordinary == compact and all(len(r) == 4 for r in compact), "changed compact clips")
    # Two searches at each opening, followed by one velocity publication.
    directory = 8*3*(4*(193+120+26)+60*64)
    velocity = 4*3*(8*4+73*64)
    require(new-full == directory+velocity, "prediction traffic")


class OwnerLloydReceipts(unittest.TestCase):
    def setUp(self):
        path = DATA/"reana.json.gz"
        self.assertEqual(sha(DATA/"lloyd_case.py.txt"), RUNNER)
        self.assertEqual(sha(path), "f46f28adc43be81650225d929cb2b0ea8cc7415c66b0bf20099f260a971448c0")
        self.records = json.loads(gzip.decompress(path.read_bytes()))

    def test_histories(self):
        check(self.records)

    def test_stale_checkpoint(self):
        self.records["restart-gas-r4-t2"]["case"]["parent"] = "0"*64
        with self.assertRaisesRegex(ValueError, "restart parent"):
            check(self.records)

    def test_missing_divergence(self):
        rows = self.records["trial-wave-r4-t2"]["ranks"][2]["diagnostics"]
        rows.pop(next(i for i, v in enumerate(rows) if v.startswith("DIVB ")))
        with self.assertRaisesRegex(ValueError, "divergence coverage"):
            check(self.records)

    def test_lost_register(self):
        for rank in self.records["prefix-gas-r2-t1"]["ranks"]:
            row = rank["trace"][-1].split()
            row[4] = "0"
            rank["trace"][-1] = " ".join(row)
        with self.assertRaisesRegex(ValueError, "lost cells"):
            check(self.records)

    def test_hidden_velocity_exchange(self):
        rows = self.records["trial-gas-r4-t2"]["ranks"][0]["diagnostics"]
        i = next(i for i, v in enumerate(rows) if v.startswith("COST "))
        data = rows[i].split()
        data[-1] = str(int(data[-1]) + 1)
        rows[i] = " ".join(data)
        with self.assertRaisesRegex(ValueError, "prediction traffic"):
            check(self.records)

    def test_retain_failed_wide_trial(self):
        path = DATA/"failed-4816.json"
        self.assertEqual(sha(path), "eb97b3d9c4a3d7b6b6773238e3fbb4a59c9f3ffd42767669faf407f9f1176631")
        doc = json.loads(path.read_bytes())
        self.assertEqual(doc["status"], "failed")
        self.assertEqual(doc["files"]["shared"], doc["files"]["incident"])

        def parse(tag):
            ranks = [dict(diagnostics=doc["counters"][f"{tag}-{r}"]) for r in range(4)]
            return totals(ranks)

        def payload(rows):
            return sum(int(line.split()[-1]) for rank in rows for line in rank)

        old, compact = parse("shared")
        new, wide = parse("incident")
        self.assertEqual(payload(wide)-payload(compact), 1011840)
        self.assertEqual(new-old, 1011840+181152)


if __name__ == "__main__":
    unittest.main()
