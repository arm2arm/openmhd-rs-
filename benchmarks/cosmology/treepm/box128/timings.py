"""Print the timing table of the early test from cases.csv."""

import csv

with open("cases.csv", encoding="utf-8") as file:
    seconds = {row["case"]: (row["workers"], row["elapsed_s"]) for row in csv.DictReader(file)}
for name, one, two in (
    ("Original serial tree", "original", "original-fine"),
    ("Reuse complete endpoint forces", "cache", "cache-fine"),
    ("Reuse and 144 deterministic tree lanes", "lanes16", None),
    ("Reuse and 144 deterministic tree lanes", "lanes96", None),
):
    print(f"| {name} | {seconds[one][0]} | {seconds[one][1]} | {seconds[two][1] if two else '—'} |")
