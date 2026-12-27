#!/usr/bin/env python3
"""Rebuild the table of orbit classes in section 7 from the archived shares.

Run from paper/final. With --check it only reports whether the table is current.
The rule is that of benchmarks/galaxy/bar/PROTOCOL.md: all three pairs change in the same
direction and the mean change exceeds the standard deviation of the runs without a hole.
"""
import csv
import sys
from pathlib import Path
from statistics import mean, stdev

PAPER = Path(__file__).resolve().parents[1]
START, END = "% begin orbits\n", "% end orbits\n"
NAMES = {"x1": "$x_1$, along the bar", "box": "Box", "x2": "$x_2$, across the bar", "x4": "$x_4$, against the bar",
         "4:1": "4:1 resonance", "corotation": "Corotation", "outer Lindblad": "Outer Lindblad resonance",
         "disk inside": "Disc inside corotation", "disk outside": "Disc outside corotation", "irregular": "Irregular"}


def rows():
    with open(PAPER.parents[1] / "benchmarks/galaxy/bar/rows/orbits.tsv") as file:
        late = [row for row in csv.DictReader(file, delimiter="\t") if float(row["gyr"]) > 2.05]
    assert set(late[0]) - {"run", "gyr"} == set(NAMES)

    def share(run, kind):
        values = [float(row[kind]) for row in late if row["run"] == run]
        assert len(values) == 10
        return mean(values)

    for kind, name in NAMES.items():
        a, b = ([share(f"{side}-{i}", kind) for i in "123"] for side in ("none", "hole"))
        change = [y - x for x, y in zip(a, b)]
        seen = (min(change) > 0 or max(change) < 0) and abs(mean(change)) > stdev(a)
        cells = [name, f"{mean(a):.1f}", f"{mean(b):.1f}", f"${mean(change):+.1f}$" if any(change) else "0", f"{stdev(a):.1f}",
                 "yes" if seen else "no", f"{share('fine-none', kind):.1f}", f"{share('fine-hole', kind):.1f}"]
        yield "    " + " & ".join(cells) + r" \\" + "\n"


if __name__ == "__main__":
    path = PAPER / "sections/06b_star_forming_galaxies.tex"
    text = path.read_text()
    assert text.count(START) == text.count(END) == 1
    head, rest = text.split(START)
    result = head + START + "".join(rows()) + END + rest.split(END)[1]
    if "--check" in sys.argv[1:]:
        sys.exit(0 if result == text else "out of date: 06b_star_forming_galaxies")
    path.write_text(result)
