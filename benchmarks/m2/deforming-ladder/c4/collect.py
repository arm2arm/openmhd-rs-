"""Reduce C4 via collect.py LOGS REPORTS OUTPUT or C3 via collect.py --c3 LOGS OUTPUT."""

import gzip
import math
import sys
from pathlib import Path

from check import CASES, HEADER, PRIOR, label, read_rows


def extract(path, case, profile="lattice"):
    wave, mesh, motion, n = case
    records, starts = {}, {}
    ladder = end = False
    start = None
    for line in path.read_text().splitlines():
        words = line.split()
        if not words:
            continue
        tag = words[0]
        if tag == "LADDER":
            if words[1:9] != [wave, str(n), mesh, motion, profile, str(2 * n), "3", str(2 * n)]:
                raise ValueError(f"{path}: wrong configuration")
            ladder = True
        elif tag == "START":
            start = int(words[1])
        elif tag == "END":
            if words[1:] != [str(2 * n)]:
                raise ValueError(f"{path}: wrong endpoint")
            end = True
        elif tag in ("STATE", "BUDGET", "MEAN", "MACRO"):
            i = int(words[1])
            if i == 0 and tag == "STATE":
                continue
            if not 1 <= i <= 2 * n:
                raise ValueError(f"{path}: unexpected interval {i}")
            if start is None or starts.setdefault(i, start) != start:
                raise ValueError(f"{path}: conflicting restart at {i}")
            if tag == "MACRO":
                # Skip planning and elapsed times, which differ by rank.
                words = words[:6] + words[8:]
            if records.setdefault((tag, i), words) != words:
                raise ValueError(f"{path}: conflicting {tag} at {i}")
    expected_end = profile == "lattice" or case in PRIOR
    if not ladder or end != expected_end:
        raise ValueError(f"{path}: incomplete period")
    for i in range(1, max(starts) + 1):
        m, state, budget = (records[tag, i] for tag in ("MACRO", "STATE", "BUDGET"))
        mean = [records["MEAN", i][2]] if profile == "lattice" else []
        if m[2] != state[2] or m[3:5] != ["8", "0"] or len(m) != 10 or len(state) != 15:
            raise ValueError(f"{path}: unexpected step at {i}")
        yield "\t".join([label(case, profile), str(i), str(starts[i]), state[2], *state[4:6],
                         *m[6:], budget[2], *mean, *state[6:]])


def previous(logs, out):
    """The C3 endpoint file was published already. Recover all histories, including partial ones."""
    series = [HEADER.replace("\tmean", "")]
    for case in CASES:
        stem = "-".join(map(str, case))
        series.extend(extract(logs / (stem + ".log"), case, "averages"))
    out.mkdir(exist_ok=True, parents=True)
    data = ("\n".join(series) + "\n").encode()
    (out / "c3-intervals.tsv.gz").write_bytes(gzip.compress(data, mtime=0))
    read_rows(out, previous=True)


def main(logs, reports, out):
    series, pairs = [HEADER], []
    for case in CASES:
        stem = "-".join(map(str, case))
        series.extend(extract(logs / (stem + ".log"), case))
        lines = (reports / (stem + ".txt")).read_text().splitlines()
        stored, = [l.split() for l in lines if l.startswith("STORED ")]
        if (stored[1:3] != [label(case), str(2 * case[-1])]
                or not math.isclose(float(stored[3]), 1 / math.sqrt(14), rel_tol=1e-14)):
            raise ValueError(f"{stem}: wrong stored wave")
        pairs.extend(l for l in lines if l.startswith(("STORED ", "FIELD ", "PAIR ", "WORST ")))
    out.mkdir(exist_ok=True, parents=True)
    data = ("\n".join(series) + "\n").encode()
    (out / "intervals.tsv.gz").write_bytes(gzip.compress(data, mtime=0))
    (out / "evolved.txt").write_text("\n".join(pairs) + "\n")
    read_rows(out)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    if sys.argv[1] == "--c3":
        previous(*map(Path, sys.argv[2:]))
    else:
        main(*map(Path, sys.argv[1:]))
