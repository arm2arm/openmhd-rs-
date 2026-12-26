"""Does the black hole change the bar? The rule of PROTOCOL.md, applied to three pairs.

usage: judge.py ROWS         the verdict
       judge.py ROWS fine    the finer pair as a table, for which there is no rule

ROWS holds none-1.tsv ... hole-3.tsv with the bar at each time and, if ready, orbits.tsv with the shares of the orbit classes.
Needs only the standard library. A quantity shows an influence if all three pairs change in the same direction
and the mean change is larger than the standard deviation of the three runs without a hole.
"""

import csv
import re
import sys
from pathlib import Path
from statistics import mean, stdev

ROWS = Path(sys.argv[1])
PAIRS = "123"


def bar(name):
    with open(ROWS / f"{name}.tsv") as file:
        begin = float(re.search(r"bar from ([\d.]+) Gyr", file.readline())[1])
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file, delimiter="\t")]
    late = [row for row in rows if row["gyr"] > 2.05]
    return {
        "Time of the bar, Gyr": begin,
        "Strength at 3 Gyr": rows[-1]["strength"],
        "Pattern speed at 3 Gyr, km/s/kpc": rows[-1]["speed"],
        "Strength, mean of 2.1 to 3.0 Gyr": mean(row["strength"] for row in late),
        "Pattern speed, mean of 2.1 to 3.0 Gyr": mean(row["speed"] for row in late),
    }


def verdict(name, without, holes):
    change = [b - a for a, b in zip(without, holes)]
    same = all(c > 0 for c in change) or all(c < 0 for c in change)
    seen = same and abs(mean(change)) > stdev(without)
    print(f"{name}\n  without {' '.join(f'{v:.4g}' for v in without)}, with {' '.join(f'{v:.4g}' for v in holes)}")
    print(f"  mean change {mean(change):+.3g}, scatter {stdev(without):.2g}: {'influence' if seen else 'no influence seen'}")
    return seen


def fine():
    names = "fine-none", "fine-hole"
    a, b = map(bar, names)
    if (ROWS / "orbits.tsv").exists():
        with open(ROWS / "orbits.tsv") as file:
            shares = [r for r in csv.DictReader(file, delimiter="\t") if float(r["gyr"]) > 2.05]
        for values, name in ((a, names[0]), (b, names[1])):
            mine = [r for r in shares if r["run"] == name]
            values.update({f"Orbits, {k}, %": mean(float(r[k]) for r in mine) for k in mine[0] if k not in ("run", "gyr")})
    for key in a:
        print(f"| {key} | {a[key]:.3g} | {b[key]:.3g} | {b[key] - a[key]:+.2g} |")


if sys.argv[2:] == ["fine"]:
    fine()
    sys.exit()
runs = {name: [bar(f"{name}-{i}") for i in PAIRS] for name in ("none", "hole")}
for key in runs["none"][0]:
    verdict(key, *([run[key] for run in runs[name]] for name in ("none", "hole")))
if (ROWS / "orbits.tsv").exists():
    with open(ROWS / "orbits.tsv") as file:
        shares = list(csv.DictReader(file, delimiter="\t"))
    kinds = [key for key in shares[0] if key not in ("run", "gyr")]
    found = []
    for kind in kinds:
        values = [[mean(float(r[kind]) for r in shares if r["run"] == f"{name}-{i}" and float(r["gyr"]) > 2.05) for i in PAIRS]
                  for name in ("none", "hole")]
        if verdict(f"Orbits, {kind}, %", *values):
            found.append(kind)
    print(f"{len(found)} of {len(kinds)} classes show an influence: {', '.join(found) or 'none'}")
