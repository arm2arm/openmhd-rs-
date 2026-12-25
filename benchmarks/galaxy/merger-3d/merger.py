"""Star formation of the merger against twice the isolated galaxy.

usage: merger.py MERGER.tsv ALONE.tsv CENTRES.tsv

The first two are `history.tsv` files. CENTRES holds the distance between the centres
of the two bulges and the share of the stars younger than 20 Myr within 2 kpc of
one of them. Needs only the standard library. There is no limit to pass.
"""

import csv
import sys


def read(path):
    with open(path) as file:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(file, delimiter="\t")]
    return rows


def twice(rows, key, time):
    for a, b in zip(rows, rows[1:]):
        if a["gyr"] <= time <= b["gyr"]:
            return 2 * (a[key] + (b[key] - a[key]) * (time - a["gyr"]) / (b["gyr"] - a["gyr"]))
    raise SystemExit(f"the isolated galaxy does not reach {time} Gyr")


pair, alone, centres = map(read, sys.argv[1:4])
first, last = pair[0], pair[-1]
ratio = [(row["sfr"] / twice(alone, "sfr", row["gyr"]), row["gyr"], row["sfr"]) for row in pair if row["gyr"] > 0.05]
print(f"{last['gyr']:.2f} Gyr in {last['steps']:.0f} steps")
print("  closest pictures: " + ", ".join(
    f"{b['kpc']:.1f} kpc at {b['gyr']:.2f} Gyr" for a, b, c in zip(centres, centres[1:], centres[2:])
    if b["kpc"] < min(a["kpc"], c["kpc"]) and 0.8 < b["kpc"] < 50))
print(f"  within 1 kpc for good from {next(b['gyr'] for a, b in reversed(list(zip(centres, centres[1:]))) if a['kpc'] >= 1):.2f} Gyr")
for name, start, end in (("before 1 Gyr", 0, 1), ("after 1.5 Gyr", 1.5, 9)):
    some = [r for r in ratio if start < r[1] <= end]
    for word, (value, time, rate) in (("largest", max(some)), ("smallest", min(some))):
        print(f"  {word} rate over two isolated galaxies {name}: {value:.2f} at {time:.2f} Gyr, {rate:.2f} solar masses per year")
print(f"  largest share of young stars within 2 kpc: {max(row['young_2kpc'] for row in centres):.1%}")
print(f"  at the end: {last['sfr']:.2f} solar masses per year, {ratio[-1][0]:.2f} of two isolated galaxies")
print(f"  new stars: {last['young_mass']:.3f}e10 solar masses, two isolated galaxies {twice(alone, 'young_mass', last['gyr']):.3f}e10")
print(f"  net over absolute momenta: {max(r['drift'] for r in pair):.2g}; metals: "
      f"{max(abs(r['metals'] / first['metals'] - 1) for r in pair):.2g}; "
      f"energy not explained by the ledger: {(last['budget'] - first['budget']) / abs(first['energy']):+.2%}")
