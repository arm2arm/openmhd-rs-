"""One 64³ interval. Use --collect LOGDIR to extract portable rows, or no arguments to replay."""

import csv
import math
import re
import sys
from pathlib import Path

FILE = Path(__file__).with_name("intervals.tsv")
REVISIONS = ("0d36366c", "f59d86e0", "b623293e", "46d5e717", "44a870d1", "44a870d1v3")
PROFILES = ("lattice", "reuse")
COLUMNS = ["revision", "profile", "nodes", "iterations", "seconds", "sha256", "start", "end"]


def unique(lines):
    item, = set(lines)
    return item


def collect(directory):
    rows = []
    for path in sorted(directory.glob("out-*.out")):
        _, rev, profile, nodes, job = path.stem.split("-")
        if rev not in REVISIONS:
            continue
        lines = path.read_text().splitlines()
        if "COMPLETE " + job not in lines:
            raise ValueError(f"{path}: no completion record")
        steps = [line.split() for line in lines if line.startswith("MACRO ")]
        if not steps or any(s[1] != "1" or s[3:5] != ["8", "0"] for s in steps):
            raise ValueError(f"{path}: not the first eight steps")
        digest = unique(line.split()[0] for line in lines if line.endswith(f"  {rev}-{profile}-{nodes}.bin"))
        states = [unique(line[len(prefix):] for line in lines if line.startswith(prefix))
                  for prefix in ("STATE 0 ", "STATE 1 ")]
        rows.append([rev, profile, nodes, unique(s[5] for s in steps),
                     f"{max(float(s[7]) for s in steps):.3f}", digest, *states])
    with FILE.open("w") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerows([COLUMNS, *rows])


def main():
    data = {}
    with FILE.open() as stream:
        for record in csv.DictReader(stream, delimiter="\t"):
            key = record["revision"], record["profile"], int(record["nodes"])
            start, end = ([float(v) for v in record[name].split()] for name in ("start", "end"))
            elapsed = float(record["seconds"])
            if (key in data or not re.fullmatch("[0-9a-f]{64}", record["sha256"])
                    or len(start) != 13 or len(end) != 13 or not all(map(math.isfinite, start + end))
                    or start[0] != 0 or not math.isclose(end[0], 1 / (128 * math.sqrt(14)), rel_tol=1e-14)
                    or not math.isfinite(elapsed) or elapsed <= 0 or int(record["iterations"]) <= 0):
                raise ValueError(f"invalid or duplicate row {key}")
            data[key] = record
    expected = {(r, p, n) for r in REVISIONS[1:3] for p in PROFILES for n in (1, 2, 4, 8)}
    expected.update((REVISIONS[0], "lattice", n) for n in (2, 8))
    expected.update((REVISIONS[3], "reuse", n) for n in (1, 2, 4, 8))
    expected.add((REVISIONS[3], "lattice", 8))
    expected.update((REVISIONS[4], "reuse", n) for n in (1, 2, 4, 8))
    expected.update((REVISIONS[5], "reuse", n) for n in (1, 8))
    if data.keys() != expected:
        raise ValueError(f"unexpected or missing runs {expected ^ data.keys()}")
    print("| Revision | Profile | Iterations | 1 node | 2 nodes | 4 nodes | 8 nodes |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for rev in REVISIONS:
        for profile in PROFILES:
            same = {n: row for (r, p, n), row in data.items() if (r, p) == (rev, profile)}
            if not same:
                continue
            unique(row["sha256"] for row in same.values())
            iterations = unique(row["iterations"] for row in same.values())
            seconds = " | ".join(f"{float(same[n]['seconds']):.1f}" if n in same else "–" for n in (1, 2, 4, 8))
            print(f"| {rev} | {profile} | {iterations} | {seconds} |")
    for field in ("start", "end"):
        unique(row[field] for row in data.values())
    print()
    print(f"{len(data)} runs. Checkpoints match within each revision and profile. Both STATE rows agree in all printed digits.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--collect":
        collect(Path(sys.argv[2]))
    else:
        main()
