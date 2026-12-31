"""Verify the cold input partition and both archived MPI snapshots."""

import json
from pathlib import Path
import re
import sys

import case

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "source-driver-mpi"))
from audit import audit, check_snapshot, compare_tables, evidence, verify_receipt
from checkpoint import decode, require


def controls():
    tests = ["permuted_groups_across_rows_and_periodic_edges",
             "stable_ties_uneven_slices_and_empty_cell_owners",
             "malformed_single_reader_and_incomplete_groups_fail_together"]
    data = json.loads((HERE / "evidence/controls.json").read_bytes())
    require(len(data) == 3 and len({r["inputs"]["solver"] for r in data.values()}) == 1,
            "control campaign")
    for j, test in enumerate(tests):
        args = ["timeout", "420", "./solver", "--exact", test, "--nocapture"]
        text = verify_receipt(data[f"c{j}"], "879428bb", f"om26-s30ck879428bbcatalogue-c{j}.1",
                              args, 1, "3Gi")
        require("test " + test + " ... " in text and "test result: ok. 1 passed; 0 failed" in text,
                test)
    return tests


def partitions(text, ranks):
    pattern = (r"CATALOGUE rank=(\d+) bytes=(\d+) raw=(\d+) joined=(\d+) "
               r"spatial=(\d+) gas=(\d+) dark=(\d+)")
    records = sorted(tuple(map(int, row)) for row in re.findall(pattern, text))
    if ranks == 1:
        require(not records, "expected the serial reader")
        return []
    require([row[0] for row in records] == list(range(ranks)), "reader ranks")
    require([sum(col) for col in list(zip(*records, strict=True))[1:]] ==
            [290210425, 128**3, 4096, 4096, 4096, 4096], "partition totals")
    names = "rank assigned_bytes raw joined spatial gas dark".split()
    output = [dict(zip(names, row, strict=True)) for row in records]
    for r, p in enumerate(output):
        def span(count):
            return (r+1)*count // ranks - r*count // ranks

        require(p["assigned_bytes"] == span(290210425) and p["raw"] > 0 and
                p["dark"] == p["joined"] == span(4096) and p["gas"] == 1024*span(4),
                "partition extent")
    return output


def compare():
    report = {"controls": controls()}
    files, receipts = evidence(case, "da34ef01", "cold30")
    histories = {}
    start = 1. / 64
    for key, data in files.items():
        rec = receipts[key]
        ranks = int(key[-1])
        require(rec["inputs"]["particles.csv"] == case.CSV_SHA and
                f"CATALOGUE_INPUT {case.CSV_SHA} 290210425" in rec["progress"], "catalogue")
        parts = partitions(rec["progress"], ranks)
        initial = decode(data[case.INITIAL], ranks, 4096, 0.1, start, start)
        require(initial["stars"] == initial["steps"] == 0 and not any(initial["total"]),
                "unexpected initial stars or sources")
        mass, metals = check_snapshot(initial, 0.)
        final, history, _, births = audit(data, ranks, 4096, 0.1, start, 0.016)
        report[key] = dict(initial_hashes=initial["hashes"], initial_pages=initial["pages"],
                           initial_baryon_error=mass, initial_metal_error=metals, final=final,
                           partitions=parts)
        histories[key] = (history, births)
    a, b = report["cold1"], report["cold3"]
    require(a["initial_hashes"] == b["initial_hashes"], "different initial records")
    require(a["final"]["hashes"] == b["final"]["hashes"], "different final records")
    require(a["initial_hashes"]["dark"] != a["final"]["hashes"]["dark"] and
            a["initial_hashes"]["gas"] != a["final"]["hashes"]["gas"], "missing evolution")
    require(histories["cold1"][1] == histories["cold3"][1], "birth history")
    report["max_relative_source_difference"] = compare_tables(histories["cold1"][0],
                                                               histories["cold3"][0])
    return report


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
